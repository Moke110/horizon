"""Versioned Writer and Reviewer access to the article's original writing references."""
from contextlib import nullcontext
import json
from uuid import uuid4

from cache.task_cache import artifact_page
from hostrun.agent_service import CommandError
from hostrun.managed_database import database_connection
from library.writer_reference import writer_reference


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS writing_versions(
        version_id TEXT PRIMARY KEY, selection TEXT NOT NULL, task_id TEXT, frontier_id TEXT,
        examples TEXT NOT NULL, codes TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS writing_draft_versions(
        draft_ref TEXT PRIMARY KEY, version_id TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS writing_choices(
        version_id TEXT NOT NULL, code_ids TEXT NOT NULL, question TEXT NOT NULL,
        asked_turn INTEGER NOT NULL, selected_id TEXT, answered_by TEXT, answered_turn INTEGER, PRIMARY KEY(version_id,code_ids))""")


def _resolve_reply(db, task_id, input_version):
    """Map one Explorer turn to at most one question and its frozen selection."""
    rows = db.execute("""SELECT version_id,selection,code_ids,selected_id,answered_turn,asked_turn
        FROM writing_choices JOIN writing_versions USING(version_id)
        WHERE task_id=? AND asked_turn<? AND (selected_id IS NULL OR answered_turn=?) ORDER BY writing_choices.rowid""",
        (task_id,input_version,input_version)).fetchall()
    reply = db.execute("""SELECT json_extract(result,'$.text') FROM agent_turns
        WHERE task_id=? AND json_extract(result,'$.input_version')=?""", (task_id,input_version)).fetchone()
    answer = reply[0].strip() if reply else ""
    for version, selection, encoded, selected, answered, _ in rows:
        if answered == input_version:
            return version,json.loads(selection),encoded,selected
    candidates = []
    for version, selection, encoded, _, _, asked in rows:
        for number, identity in enumerate(json.loads(encoded), 1):
            if answer == f"{version}/{asked}/{number}" or answer == identity or (len(rows) == 1 and answer == str(number)):
                candidates.append((version,json.loads(selection),encoded,identity))
    return candidates[0] if len(candidates) == 1 else None


def resolve_choice(home, task_id, input_version):
    with database_connection(home) as db, db:
        initialize(db)
        resolved = _resolve_reply(db, task_id, input_version)
        if resolved:
            version, selection, _, selected = resolved
            return {"instances":[{"type":"article-selection", "value":selection},
                                 {"type":"reference-choice","value":{"version_id":version,"selected_id":selected}}]}
        questions = [row[0] for row in db.execute("""SELECT question FROM writing_choices
            JOIN writing_versions USING(version_id) WHERE task_id=? AND selected_id IS NULL ORDER BY writing_choices.rowid""",
            (task_id,))]
        return {"questions":questions}


class WritingBasis:
    def __init__(self, home, version_id):
        self.home, self.version_id = home, version_id
        self.consulted = False

    @classmethod
    def start(cls, home, article, *, frontier=None, child_id=None, task_id=None, locations=None, read_frontier=None):
        version_id = child_id or uuid4().hex
        guard = locations.guard if locations is not None else nullcontext()
        with guard, database_connection(home) as db, db:
            db.execute("BEGIN IMMEDIATE")
            initialize(db)
            if not db.execute("SELECT 1 FROM writing_versions WHERE version_id=?", (version_id,)).fetchone():
                pending = db.execute("""SELECT 1 FROM writing_versions JOIN writing_choices USING(version_id)
                    WHERE task_id=? AND selection=? AND selected_id IS NULL""",
                    (task_id, json.dumps(article, sort_keys=True))).fetchone()
                if pending:
                    raise CommandError("choice_pending", "请续写原版本并提交探索者选择")
                if frontier is not None:
                    if read_frontier is None:
                        from library.pedia.frontier import FrontierService
                        FrontierService.read_in_transaction(db, frontier)
                    else:
                        read_frontier(frontier)
                if locations is None:
                    writer_reference.initialize(db)
                references = writer_reference.connect(home, locations) if locations is not None else nullcontext(db)
                with references as reference_db:
                    if locations is not None:
                        reference_db.execute("BEGIN")
                    docs = writer_reference.documents_in_transaction(reference_db, include_html=True)
                    pedia_identity = locations.current("pedia")["identity"] if locations else None
                    codes = [code for code in writer_reference.codes_in_transaction(
                        reference_db, pedia_identity=pedia_identity)
                        if not code.get("scope_disconnected") and code["frontier_id"] in (None, frontier)]
                db.execute("INSERT INTO writing_versions VALUES(?,?,?,?,?,?)",
                           (version_id, json.dumps(article, sort_keys=True), task_id, frontier,
                            json.dumps(docs), json.dumps(codes)))
        return cls(home, version_id)

    @classmethod
    def for_draft(cls, home, draft_ref):
        with database_connection(home) as db, db:
            initialize(db)
            row = db.execute("SELECT version_id FROM writing_draft_versions WHERE draft_ref=?", (draft_ref,)).fetchone()
        return cls(home, row[0] if row else None)

    def bind_draft(self, draft_ref):
        with database_connection(self.home) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM writing_choices WHERE version_id=? AND selected_id IS NULL",
                          (self.version_id,)).fetchone():
                raise CommandError("choice_pending", "请先经主代理取得探索者选择")
            db.execute("INSERT OR IGNORE INTO writing_draft_versions VALUES(?,?)", (draft_ref, self.version_id))
            stored = db.execute("SELECT version_id FROM writing_draft_versions WHERE draft_ref=?", (draft_ref,)).fetchone()
            if stored[0] != self.version_id:
                raise CommandError("version_conflict", "此草稿已绑定其他写作版本")

    def read(self, event):
        with database_connection(self.home) as db:
            row = db.execute("SELECT examples,codes,frontier_id FROM writing_versions WHERE version_id=?",
                             (self.version_id,)).fetchone()
            docs, codes, frontier = (json.loads(row[0]), json.loads(row[1]), row[2]) if row else ([], [], None)
            if event["action"] == "open_example":
                for doc in docs:
                    if doc["reference_id"] == event.get("referenceId"):
                        return artifact_page(doc["html"].encode(), "text/html", event.get("offset", 0))
                raise CommandError("unknown_example", "本版参考中没有此文档")
            choices = [{"code_ids":json.loads(ids), "selected_id":selected} for ids, selected in db.execute(
                "SELECT code_ids,selected_id FROM writing_choices WHERE version_id=? ORDER BY rowid", (self.version_id,))]
        self.consulted = True
        return {"version_id":self.version_id, "frontier_id":frontier, "codes":codes, "choices":choices,
                "examples":[{k:v for k,v in doc.items() if k != "html"} for doc in docs]}

    def require_consulted(self):
        if not self.consulted:
            with database_connection(self.home) as db:
                if db.execute("SELECT 1 FROM writing_versions WHERE version_id=? AND (codes!='[]' OR examples!='[]')",
                              (self.version_id,)).fetchone():
                    raise CommandError("unread_references", "请先读取本版写作参考")

    def request_choice(self, ids, turn):
        if not isinstance(ids, list) or not all(isinstance(i,str) for i in ids) or len(set(ids)) != len(ids) or len(ids) < 2:
            raise CommandError("invalid_conflict", "请选择本版同一范围内互相冲突的不同要求")
        with database_connection(self.home) as db, db:
            db.execute("BEGIN IMMEDIATE")
            encoded_codes, topic = db.execute("""SELECT codes,json_extract(selection,'$.topic') FROM writing_versions
                WHERE version_id=?""", (self.version_id,)).fetchone()
            codes = {code["reference_id"]:code for code in json.loads(encoded_codes)}
            if any(i not in codes for i in ids) or len({codes[i]["frontier_id"] for i in ids}) != 1:
                raise CommandError("invalid_conflict", "请选择同一范围的要求；前沿要求优先于冲突的全局要求")
            if db.execute("SELECT 1 FROM writing_draft_versions WHERE version_id=?", (self.version_id,)).fetchone():
                raise CommandError("version_closed", "此版本已写成草稿")
            pending = db.execute("SELECT code_ids FROM writing_choices WHERE version_id=? AND selected_id IS NULL",
                                 (self.version_id,)).fetchone()
            encoded = json.dumps(ids)
            if pending and pending[0] != encoded:
                raise CommandError("choice_pending", "请先完成待选要求")
            question = f"《{topic}》的写作要求发生冲突，请仅回复所选编号。多篇同时待选时请回复带版本的完整选项。\n" + "\n".join(
                f"{n}. {codes[i]['text']} (选项 {self.version_id}/{turn}/{n})" for n,i in enumerate(ids,1))
            db.execute("INSERT OR IGNORE INTO writing_choices(version_id,code_ids,question,asked_turn) VALUES(?,?,?,?)",
                       (self.version_id, encoded, question, turn))
            if db.execute("SELECT selected_id FROM writing_choices WHERE version_id=? AND code_ids=?",
                          (self.version_id, encoded)).fetchone()[0]:
                raise CommandError("choice_resolved", "此冲突已由探索者选择，请读取本版参考")
        return {"type":"reference-conflict","value":{"version_id":self.version_id,"code_ids":ids,"question":question}}

    @classmethod
    def resume(cls, home, article, choice, child, frontier):
        version_id, selected = choice["version_id"], choice["selected_id"]
        error = CommandError("invalid_choice", "需要原任务中探索者对本版待选要求的明确回复")
        with database_connection(home) as db, db:
            db.execute("BEGIN IMMEDIATE")
            initialize(db)
            version = db.execute("SELECT selection,task_id,frontier_id FROM writing_versions WHERE version_id=?",
                                 (version_id,)).fetchone()
            if not child or not version or (json.loads(version[0]),version[1]) != (article,child["task_id"]):
                raise error
            if frontier is not None and frontier != version[2]:
                raise error
            previous = db.execute("""SELECT 1 FROM writing_choices WHERE version_id=? AND
                selected_id=? AND answered_by=? AND answered_turn=?""",
                (version_id, selected, child["child_id"], child["input_version"])).fetchone()
            if previous:
                return cls(home, version_id)
            resolved = _resolve_reply(db, child["task_id"], child["input_version"])
            if not resolved or (resolved[0], resolved[3]) != (version_id, selected):
                raise error
            changed = db.execute("""UPDATE writing_choices SET selected_id=?,answered_by=?,answered_turn=?
                WHERE version_id=? AND code_ids=? AND selected_id IS NULL AND asked_turn<?""",
                (selected,child["child_id"],child["input_version"],version_id,resolved[2],child["input_version"]))
            if not changed.rowcount:
                raise error
        return cls(home, version_id)

    def require_resolved(self):
        with database_connection(self.home) as db:
            if db.execute("SELECT 1 FROM writing_choices WHERE version_id=? AND selected_id IS NULL",
                          (self.version_id,)).fetchone():
                raise CommandError("choice_pending", "请先经主代理取得探索者对冲突要求的选择")
