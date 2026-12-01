"""Independent HTML writing references in the local Library."""
from contextlib import closing, contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

from hostrun.agent_service import CommandError
from hostrun.managed_database import database_connection
from cache.task_cache import artifact_page
from library.locations import DATABASE


def initialize(db, *, legacy=True):
    db.execute("""CREATE TABLE IF NOT EXISTS reference_docs(
        reference_id TEXT PRIMARY KEY, title TEXT NOT NULL, summary TEXT NOT NULL,
        html TEXT NOT NULL, version INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS reference_doc_operations(
        operation_id TEXT PRIMARY KEY, digest TEXT NOT NULL, result TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS reference_codes(
        reference_id TEXT PRIMARY KEY, text TEXT NOT NULL, frontier_id TEXT, version INTEGER NOT NULL)""")
    if legacy:
        db.execute("DROP TABLE IF EXISTS writer_examples")
        db.execute("DROP TABLE IF EXISTS editor_writing_preferences")
        db.execute("DROP TABLE IF EXISTS editor_writing_candidates")
        db.execute("DROP TABLE IF EXISTS editor_writing_operations")


def validate(db):
    db.execute("SELECT reference_id,title,summary,html,version FROM reference_docs LIMIT 0")
    db.execute("SELECT operation_id,digest,result FROM reference_doc_operations LIMIT 0")
    db.execute("SELECT reference_id,text,frontier_id,version FROM reference_codes LIMIT 0")


@contextmanager
def connect(home, locations=None):
    if locations is None:
        with database_connection(home) as db, db:
            initialize(db)
            yield db
        return
    with locations.guard:
        path = Path(locations.current("writer-reference")["path"])
        with closing(sqlite3.connect((path / DATABASE).as_uri() + "?mode=rw", uri=True)) as db, db:
            yield db


def documents_in_transaction(db, *, include_html=False):
    columns = ("reference_id", "title", "summary", "version")
    if include_html:
        columns += ("html",)
    rows = db.execute("SELECT " + ",".join(columns) + " FROM reference_docs ORDER BY rowid")
    return [dict(zip(columns, row)) for row in rows]


def list_examples(home, *, locations=None):
    with connect(home, locations) as db:
        return documents_in_transaction(db)


def read_doc(db, reference_id):
    row = db.execute("SELECT reference_id,title,summary,version,html FROM reference_docs WHERE reference_id=?",
                     (reference_id,)).fetchone()
    if not row:
        raise CommandError("unknown_example", "未找到参照文档")
    return dict(zip(("reference_id", "title", "summary", "version", "html"), row))


def open_example(home, reference_id, offset=0, *, locations=None):
    with connect(home, locations) as db:
        return artifact_page(read_doc(db, reference_id)["html"].encode(), "text/html", offset)


def codes_in_transaction(db, *, pedia_identity=None):
    codes = [dict(zip(("reference_id", "text", "frontier_id", "version"), row)) for row in
            db.execute("SELECT reference_id,text,frontier_id,version FROM reference_codes ORDER BY rowid")]
    if pedia_identity is not None:
        bindings = _scope_libraries(db)
        for code in codes:
            if code["frontier_id"] is not None and bindings.get(code["reference_id"]) != pedia_identity:
                code["scope_disconnected"] = True
    return codes


def _scope_libraries(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='reference_code_libraries'").fetchone():
        return {}
    return dict(db.execute("SELECT reference_id, pedia_identity FROM reference_code_libraries"))


def list_codes(home, *, locations=None):
    with connect(home, locations) as db:
        return codes_in_transaction(db, pedia_identity=locations.current("pedia")["identity"] if locations else None)


def _change_code(db, action, fields, read_frontier, pedia_identity):
    identity = fields.get("reference_id")
    version = 1
    if pedia_identity is not None:
        db.execute("""CREATE TABLE IF NOT EXISTS reference_code_libraries(
            reference_id TEXT PRIMARY KEY, pedia_identity TEXT NOT NULL)""")
    if identity is not None:
        if not isinstance(identity, str):
            raise CommandError("invalid_reference", "参照要求标识无效")
        current = db.execute("SELECT version,frontier_id FROM reference_codes WHERE reference_id=?", (identity,)).fetchone()
        if not current:
            raise CommandError("unknown_reference", "未找到参照要求")
        if type(fields.get("expected_version")) is not int or fields["expected_version"] != current[0]:
            raise CommandError("version_conflict", "参照要求已更改，请重新打开")
        version = current[0] + 1
    if action == "delete_code":
        if not identity:
            raise CommandError("invalid_reference", "请选择要删除的参照要求")
        db.execute("DELETE FROM reference_codes WHERE reference_id=?", (identity,))
        if pedia_identity is not None:
            db.execute("DELETE FROM reference_code_libraries WHERE reference_id=?", (identity,))
        return {"reference_id": identity, "deleted": True}
    text, frontier = fields.get("text"), fields.get("frontier_id")
    if not isinstance(text, str) or not text.strip():
        raise CommandError("invalid_reference", "请填写参照要求")
    if frontier is not None:
        if (pedia_identity is not None and identity is not None and current[1] == frontier
                and _scope_libraries(db).get(identity) != pedia_identity):
            raise CommandError("source_library_disconnected", "来源库未连接，请重新选择适用范围")
        if read_frontier is None:
            from library.pedia.frontier import FrontierService
            row = FrontierService.read_in_transaction(db, frontier)
        else:
            row = read_frontier(frontier)
        if row["status"] == "deleted":
            raise CommandError("unknown_frontier", "此前沿已删除")
    identity = identity or "refcode-" + uuid.uuid4().hex
    db.execute("""INSERT INTO reference_codes VALUES(?,?,?,?) ON CONFLICT(reference_id) DO UPDATE SET
               text=excluded.text,frontier_id=excluded.frontier_id,version=excluded.version""",
               (identity, text.strip(), frontier, version))
    if pedia_identity is not None:
        db.execute("DELETE FROM reference_code_libraries WHERE reference_id=?", (identity,))
        if frontier is not None:
            db.execute("INSERT INTO reference_code_libraries VALUES(?, ?)", (identity, pedia_identity))
    return {"reference_id": identity, "text": text.strip(), "frontier_id": frontier, "version": version}


def change_reference(db, action, operation_id, fields, *, read_frontier=None, legacy=True, pedia_identity=None):
    if not isinstance(operation_id, str) or not 0 < len(operation_id) <= 256 or not isinstance(fields, dict):
        raise CommandError("invalid_reference", "写作参考操作无效")
    if legacy:
        initialize(db)
    digest = hashlib.sha256(json.dumps([action, fields], sort_keys=True).encode()).hexdigest()
    prior = db.execute("SELECT digest,result FROM reference_doc_operations WHERE operation_id=?", (operation_id,)).fetchone()
    if prior:
        if prior[0] != digest:
            raise CommandError("operation_conflict", "该操作已用于其他文档")
        return json.loads(prior[1])
    if action in ("save_code", "delete_code"):
        result = _change_code(db, action, fields, read_frontier, pedia_identity)
    else:
        result = _change_doc(db, action, fields)
    db.execute("INSERT INTO reference_doc_operations VALUES(?,?,?)", (operation_id, digest, json.dumps(result)))
    return result


def _change_doc(db, action, fields):
    identity = fields.get("reference_id")
    if identity is not None:
        current = read_doc(db, identity)
        if current["version"] != fields.get("expected_version"):
            raise CommandError("version_conflict", "参照文档已更改，请重新打开")
    if action == "delete_doc" and identity:
        db.execute("DELETE FROM reference_docs WHERE reference_id=?", (identity,))
        result = {"reference_id": identity, "deleted": True}
    elif action == "save_doc":
        title, summary, html = (fields.get(key) for key in ("title", "summary", "html"))
        if not all(isinstance(value, str) and value.strip() for value in (title, summary, html)):
            raise CommandError("invalid_reference", "请填写标题、摘要和正文")
        version = current["version"] + 1 if identity is not None else 1
        identity = identity or "refdoc-" + uuid.uuid4().hex
        db.execute("""INSERT INTO reference_docs VALUES(?,?,?,?,?) ON CONFLICT(reference_id) DO UPDATE SET
                   title=excluded.title,summary=excluded.summary,html=excluded.html,version=excluded.version""",
                   (identity, title.strip(), summary.strip(), html, version))
        result = {"reference_id": identity, "title": title.strip(), "summary": summary.strip(), "version": version}
    else:
        raise CommandError("invalid_reference", "参照文档操作无效")
    return result
