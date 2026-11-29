"""Immutable exemplar copies in the library writing reference."""
import uuid

from hostrun.agent_service import CommandError
from hostrun.managed_database import database_connection
from hostrun.task_cache import TaskCache, artifact_page


def _initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS writer_examples(
        reference_id TEXT PRIMARY KEY, operation_id TEXT NOT NULL UNIQUE,
        input_ref TEXT NOT NULL, title TEXT NOT NULL, media_type TEXT NOT NULL, original BLOB NOT NULL)""")


def _metadata(row):
    return dict(zip(("reference_id", "title", "media_type", "byte_length"), row))


def list_examples(home):
    with database_connection(home) as db, db:
        _initialize(db)
        return [_metadata(row) for row in db.execute(
            "SELECT reference_id,title,media_type,length(original) FROM writer_examples ORDER BY rowid")]


def add_example(home, operation_id, fields):
    title, ref = fields.get("title"), fields.get("cache_ref")
    if (not isinstance(operation_id, str) or not 0 < len(operation_id) <= 256
            or not isinstance(title, str) or not 0 < len(title.strip()) <= 500
            or not isinstance(ref, str) or set(fields) != {"title", "cache_ref"}):
        raise CommandError("invalid_example", "范例需要标题和缓存引用")
    title = title.strip()
    with database_connection(home) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _initialize(db)
        previous = db.execute("SELECT reference_id,title,media_type,length(original),input_ref FROM writer_examples "
                              "WHERE operation_id=?", (operation_id,)).fetchone()
        if previous:
            if previous[1] != title or previous[4] != ref:
                raise CommandError("operation_conflict", "范例操作标识已用于其他内容")
            return _metadata(previous[:4])
        TaskCache.initialize(db)
        reference_id = "example-" + uuid.uuid4().hex
        copied = db.execute("INSERT INTO writer_examples SELECT ?,?,?,?,media_type,data FROM role_task_cache "
                            "WHERE ref=?", (reference_id, operation_id, ref, title, ref))
        if not copied.rowcount:
            raise CommandError("cache_unavailable", "缓存引用已不可用")
        return _metadata(db.execute("SELECT reference_id,title,media_type,length(original) FROM writer_examples "
                                    "WHERE reference_id=?", (reference_id,)).fetchone())


def open_example(home, reference_id, offset=0):
    with database_connection(home) as db, db:
        _initialize(db)
        row = db.execute("SELECT original,media_type FROM writer_examples WHERE reference_id=?",
                         (reference_id,)).fetchone()
        if not row:
            raise CommandError("unknown_example", "未找到写作范例")
        return artifact_page(*row, offset)
