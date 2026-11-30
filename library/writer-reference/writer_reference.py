"""Independent HTML writing references in the local Library."""
import hashlib
import json
import uuid

from hostrun.agent_service import CommandError
from hostrun.managed_database import database_connection
from cache.task_cache import artifact_page


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS reference_docs(
        reference_id TEXT PRIMARY KEY, title TEXT NOT NULL, summary TEXT NOT NULL,
        html TEXT NOT NULL, version INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS reference_doc_operations(
        operation_id TEXT PRIMARY KEY, digest TEXT NOT NULL, result TEXT NOT NULL)""")
    db.execute("DROP TABLE IF EXISTS writer_examples")


def list_examples(home):
    with database_connection(home) as db, db:
        initialize(db)
        return [dict(zip(("reference_id", "title", "summary", "version"), row)) for row in
                db.execute("SELECT reference_id,title,summary,version FROM reference_docs ORDER BY rowid")]


def read_doc(db, reference_id):
    initialize(db)
    row = db.execute("SELECT reference_id,title,summary,version,html FROM reference_docs WHERE reference_id=?",
                     (reference_id,)).fetchone()
    if not row:
        raise CommandError("unknown_example", "未找到参照文档")
    return dict(zip(("reference_id", "title", "summary", "version", "html"), row))


def open_example(home, reference_id, offset=0):
    with database_connection(home) as db, db:
        return artifact_page(read_doc(db, reference_id)["html"].encode(), "text/html", offset)


def change_doc(db, action, operation_id, fields):
    if not isinstance(operation_id, str) or not 0 < len(operation_id) <= 256 or not isinstance(fields, dict):
        raise CommandError("invalid_reference", "参照文档操作无效")
    initialize(db)
    digest = hashlib.sha256(json.dumps([action, fields], sort_keys=True).encode()).hexdigest()
    prior = db.execute("SELECT digest,result FROM reference_doc_operations WHERE operation_id=?", (operation_id,)).fetchone()
    if prior:
        if prior[0] != digest:
            raise CommandError("operation_conflict", "该操作已用于其他文档")
        return json.loads(prior[1])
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
    db.execute("INSERT INTO reference_doc_operations VALUES(?,?,?)", (operation_id, digest, json.dumps(result)))
    return result
