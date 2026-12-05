"""Transfer Hpedia records through reviewed Knowledge operations."""
import json
import re
import uuid

from library.pedia.database import pedia_execute, pedia_executemany
from library.pedia import hpedia
from hostrun.agent_service import CommandError
from library.pedia.writing import requirements, token_count, validate_frontier, validate_qna, validate_term


KINDS = {
    "term": ("t", "card_id", ("title", "content", "aliases", "relations", "validity", "tracked", "certainty", "status")),
    "question": ("q", "question_id", ("prompt", "answer", "term_ids", "validity", "tracked", "certainty", "legacy_sources")),
    "frontier": ("f", "frontier_id", ("question", "description", "relations", "status")),
}
IDENTITY = re.compile(r"[tqf]-[0-9a-f]{32}")


def _question_content(content, term_titles, *, preserve=False):
    if not all(isinstance(content.get(field), str) for field in ("prompt", "answer")):
        return content
    prompt, answer = content["prompt"], content["answer"]
    def title_for_term(term_id):
        return term_titles.get(term_id, term_id)

    return {**content, "term_ids": content.get("term_ids", hpedia.referenced_terms(prompt, answer)),
            "prompt": prompt if preserve else hpedia.plain_question_text(prompt, title_for_term),
            "answer": answer if preserve else hpedia.plain_question_text(answer, title_for_term)}


def _entries(db, library, *, preserve=False):
    entries = []
    terms = library.query_all_in_transaction(db)
    titles = {term["card_id"]:term["title"] for term in terms}
    for kind, records in (("term", terms),
                          ("question", hpedia.list_questions(db)),
                          ("frontier", library.query_frontiers_in_transaction(db))):
        _, id_field, fields = KINDS[kind]
        for row in records:
            if row.get("status") == "deleted":
                continue
            content = {key: row[key] for key in fields if key in row}
            if kind == "question":
                content = _question_content(content, titles, preserve=preserve)
            entries.append({"kind": kind, "id": row[id_field], "content": content})
    return entries


def export(db, library):
    entries = _entries(db, library, preserve=True)
    blocked = {key for key, in pedia_execute(db, """
        SELECT DISTINCT json_extract(details,'$.key') FROM {pedia}.hpedia_reference_reviews
        WHERE json_extract(details,'$.table') IN ('knowledge_cards','hpedia_questions','frontiers')
    """)}
    blocked.update(item["id"] for item in entries
                   if any(not IDENTITY.fullmatch(ref) for ref in dependencies(item)))
    while True:
        dependents = {item["id"] for item in entries if item["id"] not in blocked and dependencies(item) & blocked}
        if not dependents:
            break
        blocked.update(dependents)
    return {"schema_version": 1, "entries": [item for item in entries if item["id"] not in blocked],
            "blocked": [{"id":item["id"],"reason":"存在待确认的历史引用"}
                        for item in entries if item["id"] in blocked]}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS hpedia_imports(
        id TEXT PRIMARY KEY, origin TEXT NOT NULL, package TEXT NOT NULL, card TEXT NOT NULL)""")


def invalid(message):
    return CommandError("invalid_import", message)


def _writing_errors(kind, content, previous):
    from library.pedia.frontier import _validate_question, frontier_description
    from library.pedia.knowledge_cards import KnowledgeCardService

    kind = "qna" if kind == "question" else kind
    limit = requirements(kind)["token_limits"]
    rules = {"term": validate_term, "qna": validate_qna, "frontier": validate_frontier}
    required = {"term": ("title", "content"), "qna": ("prompt", "answer", "term_ids"),
                "frontier": ("question", "description")}
    fields = {**previous, **content}
    changed = [field for field in (*required[kind], "aliases")
               if field in fields and (field not in previous or fields[field] != previous[field])]
    changed.extend(field for field in required[kind] if field not in fields)
    issues = {}
    for field in changed:
        value = fields.get(field)
        try:
            if kind == "term":
                if field not in fields:
                    raise invalid("必填字段")
                value = KnowledgeCardService._fields({field: value})[field]
            elif kind == "qna":
                if field == "term_ids":
                    if not isinstance(value, list) or not value or any(
                        not isinstance(ref, str) or not ref.strip() for ref in value
                    ):
                        raise invalid("至少关联一个有效术语")
                else:
                    value = hpedia._text(value, "题干" if field == "prompt" else "解答")
            elif field == "question":
                _validate_question(value)
            elif field == "description":
                frontier_description({field: value})
            rules[kind]({field: value}, previous)
        except (CommandError, UnicodeError) as error:
            issue = {"message": str(error)}
            if field in limit and isinstance(value, str):
                try:
                    issue.update(tokens=token_count(value), limit=limit[field])
                except (UnicodeError, ValueError):
                    pass
            issues[field] = issue
    return issues


def review(db, librarian, package):
    preserve = package.get("mode") == "restore"
    current = {row["id"]: row for row in _entries(db, librarian.library, preserve=preserve)}
    titles = {row["id"]:row["content"]["title"] for row in current.values() if row["kind"] == "term"}
    for entry in package["entries"]:
        if isinstance(entry, dict) and entry.get("kind") == "term" and isinstance(entry.get("content"), dict):
            identity, title = entry.get("id"), entry["content"].get("title")
            if isinstance(identity, str) and isinstance(title, str):
                titles[identity] = title
    deleted = dict(pedia_execute(db, "SELECT id,version FROM {pedia}.hpedia_deleted"))
    owners = {identity[2:]: identity[0] for identity in current}
    if pedia_execute(db, "SELECT 1 FROM {pedia}.sqlite_schema WHERE name='hpedia_identities'").fetchone():
        owners.update(pedia_execute(db, "SELECT body,prefix FROM {pedia}.hpedia_identities"))
    grouped = {}
    items = []
    for entry in package["entries"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("content"), dict):
            raise invalid("百科导入记录无效")
        kind, identity = entry.get("kind"), entry.get("id")
        if kind not in KINDS or not isinstance(identity, str) or not IDENTITY.fullmatch(identity):
            raise invalid("百科导入记录的类型或 ID 无效")
        if kind == "term" and "sources" in entry["content"]:
            content = dict(entry["content"])
            content.pop("sources")
            entry = {**entry, "content": content}
        if kind == "question":
            entry = {**entry, "content": _question_content(entry["content"], titles, preserve=preserve)}
        if kind == "frontier" and ("scope" in entry["content"] or "hard_constraints" in entry["content"]):
            from library.pedia.frontier import frontier_description
            content = dict(entry["content"])
            content["description"] = frontier_description(content)
            content.pop("scope", None)
            content.pop("hard_constraints", None)
            entry = {**entry, "content": content}
        local = current.get(identity)
        item = {**entry, "status": "skip" if local == entry else "create"}
        if identity in deleted:
            item.update(status="restore", deleted_version=deleted[identity])
        if local and item["status"] != "skip":
            item["status"] = "different"
            item["diff"] = {k: {"local": local["content"].get(k), "incoming": entry["content"].get(k)}
                            for k in sorted(local["content"].keys() | entry["content"].keys())
                            if local["content"].get(k) != entry["content"].get(k)}
        if identity[0] != KINDS[kind][0] or owners.get(identity[2:], identity[0]) != identity[0]:
            item.update(status="conflict", reason="声明类型与前缀不符或主体已被另一类型占用")
        elif set(entry["content"]) - set(KINDS[kind][2]):
            item.update(status="conflict", reason="记录包含未知字段")
        elif kind == "term" and item["status"] != "skip" and (
                entry["content"].get("status") == "archived" or
                local and local["content"].get("status") == "archived"):
            item.update(status="blocked", reason="历史归档术语仅供读取")
        if not preserve and item["status"] in ("create", "restore", "different"):
            previous = local["content"] if local and item["status"] == "different" else {}
            issues = _writing_errors(kind, item["content"], previous)
            if kind == "question" and "legacy_sources" in item["content"]:
                issues["legacy_sources"] = {"message": "历史资料来源需要通过恢复百科备份保留，或清除此字段后导入。"}
            if issues:
                item.update(status="invalid", writing_issues=issues)
        grouped.setdefault(identity[2:], []).append(item)
        items.append(item)
    for group in grouped.values():
        if len(group) > 1:
            for item in group:
                item.update(status="conflict", reason="导入文件中出现重复的 ID 主体")

    declared = set(current) | {item["id"] for item in items}
    available = declared.copy()
    archived = {identity for identity, entry in current.items()
                if entry["kind"] == "term" and entry["content"].get("status") == "archived"}
    available.difference_update(item["id"] for item in items if item["status"] in ("blocked", "conflict", "invalid"))
    # Drop blocked dependents to a fixed point; valid cycles of term links remain importable.
    while True:
        before = len(available)
        for item in items:
            if item["status"] in ("conflict", "blocked", "skip"):
                continue
            refs = item["content"].get("term_ids")
            if (not preserve and item["kind"] == "question" and isinstance(refs, list)
                    and any(isinstance(ref, str) and
                            (not ref.startswith("t-") or ref not in declared or ref in archived)
                            for ref in refs)):
                item["status"] = "invalid"
                item.setdefault("writing_issues", {})["term_ids"] = {"message": "关联术语不可用，请选择有效术语。"}
                available.discard(item["id"])
            elif item["status"] != "invalid" and dependencies(item) - available:
                item.update(status="blocked", reason="依赖的条目有冲突或尚未导入")
                available.discard(item["id"])
        if len(available) == before:
            return items


def dependencies(item):
    data = item["content"]
    references = set()
    if isinstance(data.get("relations"), list):
        references.update(ref for ref in data["relations"] if isinstance(ref, str))
    if isinstance(data.get("term_ids"), list):
        references.update(ref for ref in data["term_ids"] if isinstance(ref, str))
    for key in ("prompt", "answer", "content", "question"):
        if isinstance(data.get(key), str):
            references.update(hpedia.referenced_terms(data[key]))
    references.update(hpedia.referenced_terms(data.get("description", "")))
    return references


def request(db, librarian, request_id, package, origin, token):
    if not isinstance(request_id, str) or not request_id or not isinstance(origin, str) or not origin:
        raise invalid("导入需要请求标识和来源")
    if not isinstance(package, dict) or package.get("schema_version") != 1 or not isinstance(package.get("entries"), list):
        raise invalid("需要版本 1 的百科导出文件")
    mode = package.get("mode", "import")
    if mode not in ("import", "restore") or (mode == "restore" and origin != "gui"):
        raise invalid("恢复备份需要在桌面中确认")
    initialize(db)
    encoded = json.dumps(package, sort_keys=True)
    row = pedia_execute(db, "SELECT origin, package, card FROM {pedia}.hpedia_imports WHERE id=?", (request_id,)).fetchone()
    if row:
        if row[:2] != (origin, encoded):
            raise invalid("导入请求标识已使用")
        return json.loads(row[2])
    card = {"operation_id": request_id, "status": "pending", "mode": mode,
            "items": review(db, librarian, package),
            "expires_at": librarian.clock() + librarian.confirmation_lifetime}
    pedia_execute(db, "INSERT INTO {pedia}.hpedia_imports VALUES(?,?,?,?)", (request_id, origin, encoded, json.dumps(card)))
    return card


def write(db, librarian, item, token, *, preserve):
    library = librarian.library
    kind, identity = item["kind"], item["id"]
    content = item["content"].copy()
    if kind == "term":
        content.pop("status", None)
    command = {**content, "operation_id": str(uuid.uuid4()), "schema_version": 1}
    action = "update" if item["status"] == "different" else "create"
    kwargs = {"now": librarian.clock(), "import_id": identity, "preserve_historical_content": preserve}
    if action == "update":
        if kind == "term":
            current = library.read_in_transaction(db, identity)
        elif kind == "frontier":
            current = library.read_frontier_in_transaction(db, identity)
        else:
            current = hpedia.read(db, identity)
        command.update({KINDS[kind][1]: identity, "expected_version": current["version"]})
    if kind == "term":
        library.apply(db, action, command, token=token, **kwargs)
    elif kind == "frontier":
        library.apply_frontier(db, action, command, token=token, **kwargs)
    else:
        library.apply_question(db, action, command, **kwargs)


def decide(db, librarian, request_id, choices, origin, token):
    initialize(db)
    row = pedia_execute(db, "SELECT card,package FROM {pedia}.hpedia_imports WHERE id=? AND origin=?", (request_id, origin)).fetchone()
    if not row:
        raise invalid("找不到此导入确认")
    card = json.loads(row[0])
    if card["status"] != "pending":
        return card
    if librarian.clock() >= card["expires_at"]:
        card["status"] = "expired"
    elif choices is None:
        card["status"] = "rejected"
    else:
        if not isinstance(choices, dict):
            raise invalid("导入确认选项无效")
        package = json.loads(row[1])
        preserve = package.get("mode") == "restore" and origin == "gui"
        if card["items"] != review(db, librarian, package):
            raise invalid("本地条目已有变更，请重新导入并核对差异")
        if any(item["status"] == "invalid" for item in card["items"]):
            raise invalid("请先修正预检指出的字段")
        selected = []
        withheld = set()
        for item in card["items"]:
            if item["status"] == "restore":
                if choices.get(item["id"]) == "restore":
                    selected.append(item)
                else:
                    withheld.add(item["id"])
            if item["status"] == "different" and choices.get(item["id"]) not in ("incoming", "local"):
                raise invalid("请选择保留本地或导入版本")
            if item["status"] == "create" or (item["status"] == "different" and choices[item["id"]] == "incoming"):
                selected.append(item)
        # Keep dependent records pending when the user leaves their target deleted.
        while True:
            blocked = {item["id"] for item in selected if dependencies(item) & withheld}
            if not blocked:
                break
            withheld.update(blocked)
            selected = [item for item in selected if item["id"] not in blocked]
        restored = [item for item in selected if item["status"] == "restore"]
        for item in restored:
            identity = item["id"]
            # The transaction retains the tombstone until the replacement and all references commit.
            pedia_execute(db, "DELETE FROM {pedia}.hpedia_identities WHERE body=? AND prefix=?", (identity[2:], identity[0]))
            if item["kind"] == "frontier":
                pedia_execute(db, "DELETE FROM {pedia}.frontiers WHERE frontier_id=? AND json_extract(result,'$.status')='deleted'",
                           (identity,))
        # Introduce all term identities before installing potentially cyclic links.
        deferred = []
        for item in selected:
            if item["status"] in ("create", "restore") and item["kind"] == "term":
                content = item["content"]
                write(db, librarian, {**item, "content": {**content, "relations": [], "status": "active"}}, token, preserve=preserve)
                if content.get("relations"):
                    deferred.append({**item, "status": "different"})
            else:
                deferred.append(item)
        for item in deferred:
            write(db, librarian, item, token, preserve=preserve)
        pedia_executemany(db, "DELETE FROM {pedia}.hpedia_deleted WHERE id=?", [(item["id"],) for item in restored])
        for item in card["items"]:
            if item["id"] in withheld:
                item["status"] = "blocked" if item["status"] != "restore" else "skipped_restore"
        card["status"] = "confirmed"
    pedia_execute(db, "UPDATE {pedia}.hpedia_imports SET card=? WHERE id=?", (json.dumps(card), request_id))
    return card
