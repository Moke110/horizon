"""Strict delivery candidates and read-only, version-bound encyclopedia reviews."""
import hashlib
import re
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
import tempfile
import time

from cache.task_cache import MAX_ARTIFACT_BYTES, TaskCache
from hostrun.desktop_services.term_review import ReviewRequired, _blocks, _check, writer_receipt
from hostrun.managed_database import database_connection
from hostrun.role_communication import assignment
from library.pedia.knowledge_cards import KnowledgeCardService


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def target_snapshot(path):
    if path.resolve() != path:
        raise ReviewRequired("目标文件路径已变更，请重新选择。")
    if not path.exists():
        return None
    if not path.is_file():
        raise ReviewRequired("交付目标必须是普通文件。")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_reviewed(path, snapshot, data):
    current = target_snapshot(path)
    if current == _digest(data):
        return
    if current != snapshot:
        raise ReviewRequired("目标文件已变更，已暂停交付。")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, staging = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        if target_snapshot(path) != snapshot:
            raise ReviewRequired("目标文件已变更，已暂停交付。")
        os.replace(staging, path)
    finally:
        Path(staging).unlink(missing_ok=True)


def _project(row, fields):
    return {key: row[key] for key in fields if key in row}


def _review_fragments(row, budget):
    """Keep identity and context on each fragment of an oversized encyclopedia entry."""
    if len(json.dumps(row, ensure_ascii=False).encode("utf-8")) <= budget:
        yield row
        return
    fields = {key: value for key, value in row.items() if key in ("question", "answer", "content", "description", "aliases", "terms", "progress")}
    for key, value in sorted(fields.items(), key=lambda pair: len(str(pair[1])), reverse=True):
        if isinstance(value, (str, list)) and len(value) > 1:
            middle = len(value) // 2
            if isinstance(value, str):
                boundary = max(value.rfind(mark, middle // 2, middle) for mark in ("\n", "。", " "))
                if boundary >= middle // 2 and boundary >= 0:
                    middle = boundary + 1
            shards = (value[:middle], value[middle:])
        elif key in ("terms", "progress") and isinstance(value, list) and value:
            shards = ([term] for term in _review_fragments(value[0], budget // 2))
        else:
            continue
        for shard in shards:
            yield from _review_fragments({**row, key: shard}, budget)
        return
    raise ReviewRequired("百科条目超过审核上下文预算。")


def _review_text_values(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _review_text_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from _review_text_values(item)


def _source_quote(quote, passage):
    if not isinstance(quote, str) or not quote.strip():
        return None
    if quote in passage:
        return quote
    # Match only whitespace differences and retain the actual substring.
    pattern = r'\s+'.join(re.escape(word) for word in quote.split())
    match = re.search(pattern, passage)
    return match.group() if match else None


def review_batches(data, terms, questions, check, *, term_only=False, kinds=None, frontiers=(), passage_ready=False, item_budget=10000, rejected=None):
    text = data.decode("utf-8")
    if not text.strip() and kinds is None:
        raise ReviewRequired("候选交付物没有可审核正文。")
    term_fields = ("card_id", "version", "title", "aliases", "content", "certainty")
    terms = [_project(row, term_fields) for row in terms]
    by_id = {term["card_id"]: term for term in terms}
    questions = [
        {**_project(row, ("question_id", "version", "question", "answer", "certainty")),
         "terms": [by_id[term_id] for term_id in row.get("term_ids", ())
                   if term_id in by_id]}
        for row in questions
    ]
    passages = [text] if passage_ready else [text[start:start + 1000] for start in range(0, len(text), 1000)] or [""]
    known_terms = {name.casefold() for term in terms for name in (term["title"], *term.get("aliases", ()))}
    findings = {}
    records_by_kind = {"term": (terms, "card_id"), "qna": (questions, "question_id"),
                       "frontier": (frontiers, "frontier_id")}
    scoped = kinds is not None
    if kinds is None:
        kinds = ("term",) if term_only else ("term", "qna")
    directions = [(kind, *records_by_kind[kind]) for kind in kinds]
    for direction, records, key in directions:
        budget = item_budget
        fragments = (fragment for entry in records for fragment in _review_fragments(entry, budget))
        blocks = list(_blocks(fragments, budget)) or [[]]
        for passage in passages:
            for block in blocks:
                identities = {row[key] for row in block}
                result = check({"direction": direction, "passage": passage, "items": block,
                                **({"maintenance": True} if scoped else {})})
                if not isinstance(result, dict) or not isinstance(result.get("findings"), list):
                    raise ReviewRequired("审核结果不完整，请重试。")
                for item in result["findings"]:
                    try:
                        if not isinstance(item, dict):
                            raise ReviewRequired("审核结果缺少依据。")
                        identity, quote, reason = (item.get(field) for field in ("item_id", "quote", "reason"))
                        if rejected is not None:
                            quote = _source_quote(quote, passage)
                        if (not isinstance(quote, str) or not quote.strip() or not (quote in passage or (scoped and isinstance(identity, str) and identity in identities
                                          and any(quote in value for row in block if row[key] == identity
                                                  for value in _review_text_values(row))))
                                or not isinstance(reason, str) or not reason.strip()
                                or not ((isinstance(identity, str) and identity in identities)
                                        or (identity is None and (direction == "term" or scoped)))):
                            raise ReviewRequired("审核结果缺少当前候选稿或百科条目的依据。")
                        finding = {"direction": direction, "item_id": identity, "quote": quote, "reason": reason}
                        if identity is None and direction == "term":
                            name = item.get("term")
                            if not isinstance(name, str) or not name.strip() or ' '.join(name.casefold().split()) not in ' '.join(quote.casefold().split()):
                                raise ReviewRequired("未收录术语缺少对应原句。")
                            if name.casefold() in known_terms:
                                continue
                            finding["term"] = name
                    except ReviewRequired as error:
                        if rejected is None:
                            raise
                        rejected.append(str(error))
                        continue
                    findings[direction, identity, quote, reason] = finding
    return list(findings.values())


class StrictDelivery:
    def __init__(self, worker, turn):
        self.worker = worker
        self.turn = turn

    def _state_home(self):
        resolve_home = getattr(getattr(self.worker, "service", None), "turn_home", None)
        return resolve_home(self.turn["turn_id"], token=self.worker.service_token) if resolve_home else self.worker.home

    def _connect(self):
        return database_connection(self._state_home())

    def _library_connection(self, library):
        from library.pedia.database import pedia_connection
        home = self._state_home()
        if home == self.worker.home:
            return library.connect()
        return pedia_connection(home, library.locations)

    @staticmethod
    def _initialize(db):
        db.execute("""CREATE TABLE IF NOT EXISTS strict_delivery_candidates(
            child_id TEXT PRIMARY KEY, turn_id TEXT NOT NULL, destination TEXT NOT NULL,
            original TEXT, content BLOB NOT NULL, media TEXT NOT NULL, digest TEXT NOT NULL,
            status TEXT NOT NULL, findings TEXT NOT NULL DEFAULT '[]')""")
        db.execute("""CREATE TABLE IF NOT EXISTS strict_delivery_audits(
            child_id TEXT PRIMARY KEY, context TEXT NOT NULL, result TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS strict_delivery_rebuilds(
            child_id TEXT PRIMARY KEY, previous_id TEXT NOT NULL)""")

        db.execute("""CREATE TABLE IF NOT EXISTS strict_delivery_update_decisions(
            child_id TEXT NOT NULL, entry_id TEXT NOT NULL, version INTEGER NOT NULL,
            decision TEXT NOT NULL, PRIMARY KEY(child_id, entry_id))""")

        db.execute("""CREATE TABLE IF NOT EXISTS strict_delivery_review_basis(
            child_id TEXT PRIMARY KEY, basis TEXT, refresh INTEGER NOT NULL DEFAULT 0)""")

    def _active_pedias(self, library):
        workspace = self.turn.get("workspace")
        if workspace and hasattr(library.locations, "active_pedias"):
            return library.locations.active_pedias(workspace)
        return None

    def _pedia_snapshot(self, db, library):
        from library.locations import DATABASE
        from library.pedia import hpedia

        pedias = self._active_pedias(library)
        if pedias is None:
            terms = library.query_all_in_transaction(db)
            questions = hpedia.list_questions(db)
            identity = library.locations.current("pedia")["identity"] if library.locations else None
            versions = [[row["card_id"], row["version"]] for row in terms]
            versions.extend([row["question_id"], row["version"]] for row in questions)
            basis = _digest(json.dumps([identity, sorted(versions)]).encode("utf-8"))
            return terms, questions, identity, basis

        terms, questions, snapshots = [], [], []
        for pedia in pedias:
            identity = pedia["identity"]
            with library.locations.read_pedia(identity):
                path = library.locations.path("pedia") / DATABASE
                with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
                    source.execute("BEGIN")
                    local_terms = library.query_all_in_transaction(source)
                    local_questions = hpedia.list_questions(source)
            terms.extend({**row, "pedia_identity": identity} for row in local_terms)
            questions.extend({**row, "pedia_identity": identity} for row in local_questions)
            versions = [[row["card_id"], row["version"]] for row in local_terms]
            versions.extend([row["question_id"], row["version"]] for row in local_questions)
            snapshots.append([identity, sorted(versions)])
        basis = _digest(json.dumps(snapshots).encode("utf-8"))
        return terms, questions, None, basis


    def _reset_review(self, db, child_id):
        db.execute("UPDATE strict_delivery_candidates SET status='pending', findings='[]' WHERE child_id=?", (child_id,))
        db.execute("DELETE FROM strict_delivery_update_decisions WHERE child_id=?", (child_id,))
        db.execute("DELETE FROM strict_delivery_audits WHERE child_id=?", (child_id,))
        db.execute("""INSERT INTO strict_delivery_review_basis VALUES(?,NULL,1)
            ON CONFLICT(child_id) DO UPDATE SET basis=NULL,refresh=1""", (child_id,))

    def refreshed_candidates(self):
        with self._connect() as db, db:
            self._initialize(db)
            return [child_id for child_id, in db.execute("""SELECT child_id FROM strict_delivery_candidates
                JOIN strict_delivery_review_basis USING(child_id)
                WHERE turn_id=? AND status IN ('pending','differences') AND refresh=1""", (self.turn["turn_id"],))]

    def wait_for_pedia_edits(self, *, db=None):
        """Guard candidate production and review against unconfirmed work in this conversation."""
        if db is None:
            library = self._pedia_library()
            with library.connect() as connection, connection:
                return self.wait_for_pedia_edits(db=connection)
        pending = db.execute("""SELECT 1 FROM librarian_term_requests WHERE origin=? AND expires_at>?
            AND json_extract(result,'$.status')='pending'
            AND coalesce(json_extract(result,'$.entity'),'term') IN ('term','question') LIMIT 1""",
            ("agent:" + self.turn["task_id"], time.time())).fetchone()
        if pending:
            raise ReviewRequired("先确认本任务的百科编辑，再准备或审核交付物。")

    def _candidate(self, child):
        result = child["result"]
        try:
            payload = json.loads(result)
        except ValueError:
            payload = None
        if not isinstance(payload, dict) or "delivery" not in payload:
            payload = {"text": result}
        else:
            payload = payload["delivery"]
            if not isinstance(payload, dict) or (set(payload) - {"text", "cache_ref", "target"}):
                raise ReviewRequired("候选交付物格式无效。")
        target = payload.get("target")
        destination = ""
        cache = TaskCache(self.worker.home, task=self.turn)
        if target is not None:
            if not isinstance(target, str) or not target or target not in self.turn.get("text", ""):
                raise ReviewRequired("交付路径必须由探索者在本任务中指定。")
            workspace = self.turn.get("workspace")
            if self.turn.get("workspace_transfer") and workspace:
                from hostrun.desktop_services.workspace_identity import inspect_workspace, relocate_path
                aliases = inspect_workspace(workspace).get("origins", [])
                target = relocate_path(target, aliases, workspace)
            path = Path(target)
            if not path.is_absolute():
                if not self.turn.get("workspace"):
                    raise ReviewRequired("相对交付路径需要当前工作区。")
                path = Path(self.turn["workspace"]) / path
            if path.resolve() != path:
                raise ReviewRequired("交付路径不能包含重定向或父级路径。")
            if self.turn.get("workspace_transfer") and workspace and not path.is_relative_to(workspace):
                raise ReviewRequired("恢复的交付任务需要在当前工作区选择目标。")
            if path.is_relative_to(self.worker.home.resolve()):
                raise ReviewRequired("交付目标不能位于智能体私有数据目录。")
            destination = str(path)
        article = [item["value"]["cache_ref"] for item in child.get("instances", ())
                   if item["type"] == "article-draft"]
        if len(article) > 1:
            raise ReviewRequired("请分别派发每个独立作品。")
        ref = article[0] if article else payload.get("cache_ref")
        if ref:
            data, media = cache.read(ref)
        else:
            text = payload.get("text")
            if not isinstance(text, str):
                raise ReviewRequired("候选交付物需提供文字或缓存引用。")
            data, media = text.encode("utf-8"), "text/plain"
        if not data or len(data) > MAX_ARTIFACT_BYTES:
            raise ReviewRequired("候选交付物为空或超过缓存容量。")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ReviewRequired("严格模式交付需要可审核的 UTF-8 内容。") from error
        return destination, data, media

    def stage(self, child):
        receipt = writer_receipt(child, strict=True)
        if not receipt.get("term_review_required"):
            return receipt
        with self._connect() as db, db:
            self._initialize(db)
            if db.execute("SELECT 1 FROM strict_delivery_candidates WHERE child_id=? AND turn_id=?",
                          (child["child_id"], self.turn["turn_id"])).fetchone():
                return receipt
        if "task_id" in self.turn:
            self.wait_for_pedia_edits()
        destination, data, media = self._candidate(child)
        if self.turn.get('workspace') and self.turn.get('task_id'):
            from hostrun.desktop_services.strict_output import StrictOutput
            StrictOutput(self.worker, self.turn).stage(data)
        original = target_snapshot(Path(destination)) if destination else None
        with self._connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._initialize(db)
            if db.execute("SELECT 1 FROM strict_delivery_candidates WHERE child_id=?", (child["child_id"],)).fetchone():
                return receipt
            previous = assignment(child["input_text"]).get("supersedes")
            if previous:
                prior = db.execute("""SELECT original FROM strict_delivery_candidates
                    WHERE turn_id=? AND destination=? AND child_id=? AND status IN ('approved','rebuild')""",
                    (self.turn["turn_id"], destination, previous)).fetchone()
                if prior is None:
                    raise ReviewRequired("重新构建必须对应当前候选版本。")
                applied = db.execute("SELECT result FROM strict_delivery_audits WHERE child_id=?", (previous,)).fetchone()
                if applied and applied[0] and json.loads(applied[0]).get("executed_updates"):
                    raise ReviewRequired("此版本的百科更新已执行，必须交付同一版本。")
                original = prior[0]
                db.execute("UPDATE strict_delivery_candidates SET status='superseded' WHERE child_id=?", (previous,))
                db.execute("INSERT INTO strict_delivery_rebuilds VALUES(?,?)", (child["child_id"], previous))
            elif destination and db.execute("""SELECT 1 FROM strict_delivery_candidates
                    WHERE turn_id=? AND destination=? AND status<>'superseded'""",
                    (self.turn["turn_id"], destination)).fetchone():
                raise ReviewRequired("目标已有候选版本。重新构建时请标记被替换版本。")
            db.execute("INSERT OR IGNORE INTO strict_delivery_candidates VALUES(?,?,?,?,?,?,?,?,?)",
                       (child["child_id"], self.turn["turn_id"], destination, original, data,
                        media, _digest(data), "pending", "[]"))
        return receipt

    def review(self, child_id):
        with self._connect() as db, db:
            self._initialize(db)
            row = db.execute("""SELECT content,digest,status,findings,media FROM strict_delivery_candidates
                WHERE child_id=? AND turn_id=?""", (child_id, self.turn["turn_id"])).fetchone()
        if row is None or row[2] == "superseded":
            raise ReviewRequired("找不到当前任务的候选版本。")
        data, digest, status, findings, media = row
        if status in ("approved", "differences"):
            library = self._pedia_library()
            if self._active_pedias(library) is not None:
                with self._library_connection(library) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    reviewed = db.execute("SELECT basis FROM strict_delivery_review_basis WHERE child_id=?",
                                          (child_id,)).fetchone()
                    audited = db.execute("SELECT result FROM strict_delivery_audits WHERE child_id=?",
                                         (child_id,)).fetchone()
                    executed = audited and audited[0] and json.loads(audited[0]).get("executed_updates")
                    if reviewed and not executed and self._pedia_snapshot(db, library)[3] != reviewed[0]:
                        self._reset_review(db, child_id)
                        status = "pending"
        if status == "pending":
            worker = self.worker
            library = self._pedia_library()
            with self._library_connection(library) as db, db:
                db.execute("BEGIN")
                self.wait_for_pedia_edits(db=db)
                terms, questions, _, basis = self._pedia_snapshot(db, library)
            if media == "text/html":
                from hostrun.report_review import visible_text
                review_data = visible_text(data).encode("utf-8")
            else:
                review_data = data
            findings = ([] if self._active_pedias(library) == []
                        else review_batches(review_data, terms, questions, lambda request: _check(worker, request)))
            status = "differences" if findings else "approved"
            with self._library_connection(library) as db, db:
                db.execute("BEGIN IMMEDIATE")
                self.wait_for_pedia_edits(db=db)
                if self._pedia_snapshot(db, library)[3] != basis:
                    raise ReviewRequired("双审核期间百科已变化，请重新审核同一候选。")
                changed = db.execute("""UPDATE strict_delivery_candidates SET status=?,findings=?
                    WHERE child_id=? AND turn_id=? AND digest=? AND status='pending'""",
                    (status, json.dumps(findings, ensure_ascii=False), child_id, self.turn["turn_id"], digest)).rowcount
                if changed:
                    db.execute("""INSERT INTO strict_delivery_review_basis VALUES(?,?,0)
                        ON CONFLICT(child_id) DO UPDATE SET basis=excluded.basis""", (child_id, basis))
            if not changed:
                return self.review(child_id)
        else:
            findings = json.loads(findings)
        receipt = {"status": "succeeded", "writer_child_id": child_id, "candidate_digest": digest,
                   "term_review": {"decision": status, "reviewer": "char-reviewer", "findings": findings}}
        if status == "approved":
            self._report_receipt(child_id, receipt)
        return receipt

    def audit_context(self, child_id):
        """Freeze the original goal, findings and encyclopedia versions for a fresh Executor."""
        with self._connect() as db, db:
            self._initialize(db)
            candidate = db.execute("""SELECT digest,findings,status,content,media FROM strict_delivery_candidates
                WHERE child_id=? AND turn_id=?""", (child_id, self.turn["turn_id"])).fetchone()
            if not candidate or candidate[2] == "superseded":
                raise ReviewRequired("核查需要当前任务的候选版本。")
            prior = db.execute("SELECT context,result FROM strict_delivery_audits WHERE child_id=?", (child_id,)).fetchone()
            if prior:
                return json.loads(prior[0]), json.loads(prior[1]) if prior[1] else None
            if candidate[2] != "differences":
                raise ReviewRequired("只有待核查差异的候选版本可派发核查。")
            history = [json.loads(result) for result, in db.execute("""WITH RECURSIVE chain(id) AS (
                SELECT previous_id FROM strict_delivery_rebuilds WHERE child_id=?
                UNION ALL SELECT previous_id FROM strict_delivery_rebuilds JOIN chain ON child_id=chain.id
                ) SELECT result FROM strict_delivery_audits JOIN chain ON child_id=chain.id WHERE result IS NOT NULL""",
                (child_id,))]
        library = self._pedia_library()
        findings = json.loads(candidate[1])
        ids = {item["item_id"] for item in findings if item.get("item_id")}
        entries = {}
        with self._library_connection(library) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.wait_for_pedia_edits(db=db)
            all_terms, questions, identity, basis = self._pedia_snapshot(db, library)
            reviewed = db.execute("SELECT basis FROM strict_delivery_review_basis WHERE child_id=?", (child_id,)).fetchone()
            changed = not reviewed or reviewed[0] != basis
            if changed:
                self._reset_review(db, child_id)
            terms = {entry["card_id"]: entry for entry in all_terms}
            for key in ids.intersection(terms):
                entries[key] = _project(terms[key], ("card_id", "title", "content", "version", "certainty", "pedia_identity"))
            for row in questions:
                if row["question_id"] in ids:
                    entries[row["question_id"]] = {
                        **_project(row, ("question_id", "question", "answer", "version", "certainty", "term_ids", "pedia_identity")),
                        "terms": [_project(terms[key], ("card_id", "title", "content", "version", "certainty", "pedia_identity"))
                                  for key in row.get("term_ids", ()) if key in terms],
                    }
        if changed:
            raise ReviewRequired("审核后的百科已变化，请重新审核同一候选。")
        cache = TaskCache(self.worker.home, task=self.turn)
        reference = cache.put(candidate[3], candidate[4], operation_id=child_id + ':audit-candidate')["cache_ref"]
        context = {"candidate_id": child_id, "digest": candidate[0], "goal": self.turn["text"],
                   "candidate_ref": reference, "findings": findings, "entries": entries, "previous": history,
                   "pedia_identity": identity, "pedia_basis": basis}
        with self._connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO strict_delivery_audits VALUES(?,?,NULL)",
                       (child_id, json.dumps(context, ensure_ascii=False)))
            prior = db.execute("SELECT context,result FROM strict_delivery_audits WHERE child_id=?", (child_id,)).fetchone()
            return json.loads(prior[0]), json.loads(prior[1]) if prior[1] else None

    def record_audit(self, candidate_id, child):
        from hostrun.desktop_services.delivery_audit import audit_differences
        context, prior = self.audit_context(candidate_id)
        if prior:
            return prior
        envelope = assignment(child["input_text"])
        if (child.get("status") != "succeeded" or child.get("candidate") is not False
                or envelope.get("verifies") != candidate_id
                or envelope.get("auditBasis", context["pedia_basis"]) != context["pedia_basis"]):
            raise ReviewRequired("需要对当前审核依据派发独立 Executor 的完整核查结果。")
        try:
            verification = json.loads(child["result"])
        except ValueError as error:
            raise ReviewRequired("核查结果必须为结构化 JSON。") from error
        cache = TaskCache(self.worker.home, task=self.turn)
        audit = audit_differences(context["findings"], context["entries"], verification,
                                  lambda ref: cache.read(ref)[0], context["previous"])
        audit.update(candidate_id=candidate_id, candidate_digest=context["digest"], goal=context["goal"],
                     verifier_id=child["child_id"], attempts=len(context["previous"]) + 1,
                     previous_rejections=[change["reason"] for prior in context["previous"]
                                          for change in prior["changes"] if change["action"] == "rebuild"])
        library = self._pedia_library()
        with self._library_connection(library) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT result FROM strict_delivery_audits WHERE child_id=?", (candidate_id,)).fetchone()[0]
            if prior:
                return json.loads(prior)
            active = db.execute("""SELECT 1 FROM strict_delivery_candidates
                WHERE child_id=? AND turn_id=? AND digest=? AND status='differences'""",
                (candidate_id, self.turn["turn_id"], context["digest"])).fetchone()
            if not active:
                raise ReviewRequired("候选版本已变更，请重新核查。")
            changed = self._pedia_snapshot(db, library)[3] != context["pedia_basis"]
            if changed:
                self._reset_review(db, candidate_id)
            elif audit["decision"] == "automatic":
                self._apply_updates(db, library, candidate_id, audit, context)
            else:
                self._store_audit(db, candidate_id, audit)
        if changed:
            raise ReviewRequired("核查期间百科已变化，请重新审核同一候选。")
        return audit

    def _pedia_library(self):
        from hostrun.domain_operations import KnowledgeOperations
        worker = self.worker
        cards = KnowledgeCardService(worker.home, token=worker.service_token, locations=worker.library_locations)
        return KnowledgeOperations(cards, token=worker.service_token, locations=worker.library_locations).library

    @staticmethod
    def _store_audit(db, candidate_id, audit):
        db.execute("UPDATE strict_delivery_audits SET result=? WHERE child_id=?",
                   (json.dumps(audit, ensure_ascii=False), candidate_id))
        db.execute("UPDATE strict_delivery_candidates SET status=? WHERE child_id=?",
                   (audit["decision"], candidate_id))

    @staticmethod
    def _update_groups(audit):
        groups = {}
        for change in audit["changes"]:
            if change["action"] in ("requires_confirmation", "automatic"):
                entry = change["entry"]
                groups.setdefault(entry.get("card_id") or entry["question_id"], []).append(change)
        return groups

    @staticmethod
    def _update_details(changes):
        return ("\n\n".join(dict.fromkeys(change["proposed_content"] for change in changes)),
                "\n".join(dict.fromkeys(change["reason"] for change in changes)))

    @contextmanager
    def _entry_storage(self, db, library, identity):
        from hostrun.agent_service import CommandError
        from library.locations import DATABASE

        if not identity or library.locations.current("pedia")["identity"] == identity:
            yield
            return
        if not hasattr(library.locations, "read_pedia"):
            raise CommandError("location_changed", "百科位置已切换")
        try:
            with library.locations.read_pedia(identity):
                pedia = library.locations.current("pedia")
        except CommandError as error:
            if error.code != "invalid_pedia":
                raise
            raise CommandError("location_changed", "原百科条目不可用") from error
        path = Path(pedia["path"]) / DATABASE
        attached = [(schema, file) for _, schema, file in db.execute("PRAGMA database_list")
                    if schema != "temp"]
        same_file = next((schema for schema, file in attached if file and Path(file).resolve() == path.resolve()), None)
        schema = same_file or ("pedia_" + hashlib.sha256(identity.encode()).hexdigest())
        if same_file is None:
            if len(attached) - 1 >= db.getlimit(sqlite3.SQLITE_LIMIT_ATTACHED):
                raise CommandError("invalid_library_location", "本次原子提交涉及过多百科，未写入任何更新。")
            db.execute(f"ATTACH DATABASE ? AS {schema}", (path.as_uri() + "?mode=rw",))
            if db.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                raise CommandError("invalid_library_location", "数据事务需要 SQLite 回滚日志")
        old_schema = db.pedia_schema
        db.pedia_schema = schema
        try:
            yield
        finally:
            db.pedia_schema = old_schema

    def _update_entry(self, db, library, entry_id, kind, context):
        from hostrun.agent_service import CommandError
        from library.pedia import hpedia

        owner = context.get("entries", {}).get(entry_id, {}).get("pedia_identity")
        if not owner and context.get("pedia_identity") and context["pedia_identity"] != library.locations.current("pedia")["identity"]:
            raise CommandError("location_changed", "百科位置已切换")
        with self._entry_storage(db, library, owner):
            entry = library.read_in_transaction(db, entry_id) if kind == "term" else hpedia.read(db, entry_id)
        if entry.get("status", "active") != "active":
            raise CommandError("entry_inactive", "条目已停用")
        return entry


    def _apply_updates(self, db, library, candidate_id, audit, context, cards=()):
        from hostrun.agent_service import CommandError

        digest, destination, original = db.execute(
            "SELECT digest,destination,original FROM strict_delivery_candidates WHERE child_id=?",
            (candidate_id,)).fetchone()
        if destination and target_snapshot(Path(destination)) not in (original, digest):
            raise CommandError("delivery_target_changed", "目标文件已变更，已暂停交付。")
        confirmed = {card["entry_id"]: card for card in cards}
        prepared, stale = [], []
        for entry_id, changes in self._update_groups(audit).items():
            entry = changes[0]["entry"]
            kind = "term" if "card_id" in entry else "qna"
            field = "content" if kind == "term" else "answer"
            confirmation = confirmed.get(entry_id)
            action = "requires_confirmation" if confirmation else "automatic"
            proposed, reason = self._update_details(changes)
            expected = confirmation["version"] if confirmation else entry["version"]
            try:
                current = self._update_entry(db, library, entry_id, kind, context)
            except CommandError as error:
                if error.code not in ("not_found", "location_changed", "entry_inactive"):
                    raise
                current = None
            if current is None or current["version"] != expected:
                stale.append(entry_id)
                continue
            prepared.append({"entry_id": entry_id, "kind": kind,
                             "title": current.get("title", current.get("question")), "action": action,
                             "original": current[field], "updated": proposed, "reason": reason,
                             "version": current["version"], "candidate_id": candidate_id})
        if stale:
            audit.update(decision="rebuild", invalidated_entries=stale)
        else:
            for record in prepared:
                identity = record["entry_id"]
                command = {"schema_version": 1, "expected_version": record["version"],
                           "operation_id": f"strict-update:{candidate_id}:{identity}"}
                owner = context.get("entries", {}).get(identity, {}).get("pedia_identity")
                with self._entry_storage(db, library, owner):
                    if record["kind"] == "term":
                        library.apply(db, "update", {**command, "card_id": identity, "content": record["updated"]},
                                      token=self.worker.service_token, origin="manual")
                    else:
                        library.apply_question(db, "update", {**command, "question_id": identity, "answer": record["updated"]},
                                               now=time.time())
            audit.update(decision="approved", executed_updates=prepared)
        self._store_audit(db, candidate_id, audit)
        if audit["decision"] == "approved":
            self._record_article_receipt(db, candidate_id)
        return audit["decision"]

    def _update_rows(self, db, library):
        from hostrun.agent_service import CommandError
        rows = db.execute("""SELECT child_id,digest,content,destination,result,context
            FROM strict_delivery_candidates JOIN strict_delivery_audits USING(child_id)
            WHERE turn_id=? AND status='requires_confirmation' ORDER BY strict_delivery_candidates.rowid""",
            (self.turn["turn_id"],)).fetchall()
        for candidate_id, digest, content, destination, audit, context in rows:
            audit, context = json.loads(audit), json.loads(context)
            decisions = {entry_id: (version, decision) for entry_id, version, decision in db.execute(
                "SELECT entry_id,version,decision FROM strict_delivery_update_decisions WHERE child_id=?",
                (candidate_id,))}
            for entry_id, changes in self._update_groups(audit).items():
                if not any(change["action"] == "requires_confirmation" for change in changes):
                    continue
                entry = changes[0]["entry"]
                kind = "term" if "card_id" in entry else "qna"
                field = "content" if kind == "term" else "answer"
                try:
                    with library.connect() as entry_db:
                        current = self._update_entry(entry_db, library, entry_id, kind, context)
                except CommandError:
                    current = None
                proposed, reason = self._update_details(changes)
                version = current["version"] if current else None
                stale = version != entry["version"]
                approval = decisions.get(entry_id)
                yield {
                    "candidate_id": candidate_id, "digest": digest, "entry_id": entry_id,
                    "turn_id": self.turn["turn_id"], "kind": kind, "version": version,
                    "title": entry.get("title", entry.get("question")),
                    "original": current[field] if current else None,
                    "proposed_content": None if stale else proposed,
                    "reason": "百科条目已变化，需按当前内容和确定性重新审核。" if stale else reason,
                    "deliverable": destination or content.decode("utf-8"),
                    "approved": not stale and version is not None and approval == (version, "approve"),
                    "refreshed": stale and version is not None,
                }

    def update_previews(self, library):
        with self._library_connection(library) as db, db:
            self._initialize(db)
            return list(self._update_rows(db, library))

    def decide_update(self, library, preview, choice):
        from hostrun.agent_service import CommandError

        if choice not in ("approve", "decline"):
            raise CommandError("invalid_decision", "请选择同意或退回此版本。")
        with self._library_connection(library) as db, db:
            self._initialize(db)
            db.execute("BEGIN IMMEDIATE")
            candidate_id = preview.get("candidate_id")
            cards = [card for card in self._update_rows(db, library) if card["candidate_id"] == candidate_id]
            card = next((item for item in cards if item["entry_id"] == preview.get("entry_id")), None)
            if card is None or card["digest"] != preview.get("digest"):
                repeated = db.execute("""SELECT strict_delivery_candidates.status,digest,version,decision
                    FROM strict_delivery_candidates JOIN strict_delivery_update_decisions USING(child_id)
                    WHERE child_id=? AND turn_id=? AND entry_id=?""",
                    (candidate_id, self.turn["turn_id"], preview.get("entry_id"))).fetchone()
                if choice == "approve" and repeated == ("approved", preview.get("digest"), preview.get("version"), "approve"):
                    return "approved"
                raise CommandError("preview_changed", "候选已变更，请重新打开百科更新。")
            result, context = db.execute("SELECT result,context FROM strict_delivery_audits WHERE child_id=?",
                                         (candidate_id,)).fetchone()
            audit, context = json.loads(result), json.loads(context)
            if choice == "approve":
                if card["version"] is None:
                    return "requires_confirmation"
                stale_basis = context.get("pedia_basis") and self._pedia_snapshot(db, library)[3] != context["pedia_basis"]
                if stale_basis or any(item["refreshed"] for item in cards):
                    self._reset_review(db, candidate_id)
                    return "reassess"
                if card["version"] != preview.get("version"):
                    return "requires_confirmation"
            if choice == "decline":
                audit["decision"] = "rebuild"
                audit["user_declined"] = card["entry_id"]
                db.execute("DELETE FROM strict_delivery_update_decisions WHERE child_id=?", (candidate_id,))
                self._store_audit(db, candidate_id, audit)
                return "rebuild"
            db.execute("""INSERT INTO strict_delivery_update_decisions VALUES(?,?,?,'approve')
                ON CONFLICT(child_id,entry_id) DO UPDATE SET version=excluded.version,decision=excluded.decision""",
                (candidate_id, card["entry_id"], card["version"]))
            cards = [item for item in self._update_rows(db, library) if item["candidate_id"] == candidate_id]
            if not all(item["approved"] for item in cards):
                return "requires_confirmation"
            return self._apply_updates(db, library, candidate_id, audit, context, cards)

    def executed_updates(self):
        with self._connect() as db, db:
            self._initialize(db)
            return [
                record
                for result, in db.execute("""SELECT result
                    FROM strict_delivery_candidates JOIN strict_delivery_audits USING(child_id)
                    WHERE turn_id=? AND status IN ('approved','released') AND result IS NOT NULL
                    ORDER BY strict_delivery_candidates.rowid""", (self.turn["turn_id"],))
                for record in json.loads(result).get("executed_updates", ())
            ]

    def declined_candidates(self):
        with self._connect() as db, db:
            self._initialize(db)
            return [
                {"candidate_id": candidate_id, "entry_id": audit["user_declined"]}
                for candidate_id, result in db.execute("""SELECT child_id,result
                    FROM strict_delivery_candidates JOIN strict_delivery_audits USING(child_id)
                    WHERE turn_id=? AND status='rebuild' AND result IS NOT NULL""", (self.turn["turn_id"],))
                if (audit := json.loads(result)).get("user_declined")
            ]

    def audit_receipt(self, audit):
        receipt = {"status": "succeeded", "delivery_audit": audit}
        if audit["decision"] == "approved":
            self._report_receipt(audit["candidate_id"], receipt)
        return receipt

    def rebuild_context(self, child_id):
        with self._connect() as db, db:
            self._initialize(db)
            prior = db.execute("""SELECT status,result FROM strict_delivery_candidates
                LEFT JOIN strict_delivery_audits USING(child_id) WHERE child_id=? AND turn_id=?""",
                (child_id, self.turn["turn_id"])).fetchone()
        if prior is None or prior[0] not in ("rebuild", "approved", "superseded"):
            raise ReviewRequired("需完成差异核查，才能重新构建该版本。")
        audit = json.loads(prior[1]) if prior[1] else None
        if audit and audit["decision"] not in ("rebuild", "approved"):
            raise ReviewRequired("该候选版本不能重新构建。")
        if audit and audit.get("executed_updates"):
            raise ReviewRequired("此版本的百科更新已执行，必须交付同一版本。")
        return {"goal": self.turn["text"], "changes": audit["changes"] if audit else [],
                "invalidated_entries": audit.get("invalidated_entries", []) if audit else []}

    @staticmethod
    def _record_article_receipt(db, child_id):
        from hostrun.report_review import initialize, record_review

        if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='agent_children'").fetchone():
            return []
        row = db.execute("SELECT result FROM agent_children WHERE child_id=?", (child_id,)).fetchone()
        child = json.loads(row[0]) if row else {}
        drafts = [item for item in child.get("instances", ()) if item["type"] == "article-draft"]
        if not drafts:
            return []
        draft, = drafts
        review = {"type": "article-review", "value": {"draft_ref": draft["value"]["cache_ref"],
                  "issues": [], "explained_terms": [], "definition_conflicts": []}}
        initialize(db)
        if not db.execute("SELECT 1 FROM article_reviews WHERE review_id=?", (child_id,)).fetchone():
            record_review(db, {"instances": [draft]}, [review], child_id)
        return [draft, review]

    def _report_receipt(self, child_id, receipt):
        with self._connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            instances = self._record_article_receipt(db, child_id)
        if instances:
            receipt.update(review_id=child_id, instances=instances)

    def require_archive_review(self, review_id=None, digest=None):
        if isinstance(review_id, str):
            review_id = review_id.removeprefix("agent-child:")
        with self._connect() as db, db:
            self._initialize(db)
            row = db.execute("""SELECT 1 FROM strict_delivery_candidates
                WHERE turn_id=? AND status='approved' AND media='text/html'
                AND (? IS NULL OR child_id=?) AND (? IS NULL OR digest=?)""",
                (self.turn["turn_id"], review_id, review_id, digest, digest)).fetchone()
        if (not review_id and not digest) or row is None:
            raise ReviewRequired("当前报道版本尚未通过严格模式双审核。")

    def has_registered_delivery(self):
        with self._connect() as db, db:
            self._initialize(db)
            return bool(db.execute("""SELECT 1 FROM strict_delivery_candidates
                WHERE turn_id=? AND status<>'superseded' LIMIT 1""", (self.turn["turn_id"],)).fetchone())

    def result(self, fallback):
        with self._connect() as db, db:
            self._initialize(db)
            rows = db.execute("""SELECT destination,original,content,status,child_id FROM strict_delivery_candidates
                WHERE turn_id=? AND status<>'superseded' ORDER BY rowid""", (self.turn["turn_id"],)).fetchall()
            registered = {child_id for child_id, in db.execute(
                "SELECT child_id FROM strict_delivery_candidates WHERE turn_id=?", (self.turn["turn_id"],))}
        for child in self.worker.service.list_children(self.worker.task_id, token=self.worker.service_token):
            if (child["input_version"] == self.turn["input_version"] and child["child_id"] not in registered
                    and writer_receipt(child, strict=True).get("term_review_required")):
                raise ReviewRequired("交付候选尚未登记审核。")
        if not rows:
            return fallback
        stopped = [row[4] for row in rows if row[3] == "user_action"]
        if stopped:
            summaries = []
            for child_id in stopped:
                _, audit = self.audit_context(child_id)
                conflict = "；".join(change["reason"] for change in audit["repeated"])
                attempts = "；".join(audit["previous_rejections"])
                summaries.append(f"原目标：{audit['goal']}\n重复冲突：{conflict}\n"
                                 f"尝试次数：{audit['attempts']}。此前退回原因：{attempts}。\n"
                                 "请调整目标或停止任务。")
            return "\n\n".join(summaries)
        if any(row[3] not in ("approved", "released") for row in rows):
            raise ReviewRequired("候选交付物仍在等待双审核或差异处理。")
        for destination, original, data, _, _ in rows:
            if not destination:
                continue
            workspace = self.turn.get("workspace")
            if self.turn.get("workspace_transfer") and workspace and not Path(destination).is_relative_to(workspace):
                raise ReviewRequired("恢复的交付任务需要在当前工作区选择目标。")
            if target_snapshot(Path(destination)) not in (original, _digest(data)):
                raise ReviewRequired("目标文件已变更，已暂停交付。")
        texts = []
        for destination, original, data, _, _ in rows:
            if destination:
                write_reviewed(Path(destination), original, data)
                texts.append("已写入 " + destination)
            else:
                texts.append(data.decode("utf-8"))
        return "\n\n".join(texts)
