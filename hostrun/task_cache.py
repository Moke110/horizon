"""Temporary task artifacts shared by Horizon roles."""
import base64
import re
import uuid

from hostrun.agent_service import CommandError
from hostrun.managed_database import database_connection

MAX_ARTIFACT_BYTES = 10 * 1024 * 1024


def artifact_page(data, media, offset):
    if type(offset) is not int or not 0 <= offset < len(data):
        raise CommandError("invalid_offset", "缓存读取位置无效")
    result = {"media_type":media, "byte_length":len(data)}
    if media.startswith("text/") or media == "application/json":
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise CommandError("invalid_encoding", "文本缓存需要有效的 UTF-8 编码") from error
        if offset >= len(text):
            raise CommandError("invalid_offset", "缓存读取位置无效")
        part = text[offset:offset + 16000]
        return {**result, "text":part, "next_offset":offset + len(part) if offset + len(part) < len(text) else None}
    chunk = data[offset:offset + 12000]
    return {**result, "base64":base64.b64encode(chunk).decode("ascii"),
            "next_offset":offset + len(chunk) if offset + len(chunk) < len(data) else None}


class TaskCache:
    def __init__(self, home):
        self.home = home

    @staticmethod
    def initialize(db):
        db.execute("""CREATE TABLE IF NOT EXISTS role_task_cache(
            ref TEXT PRIMARY KEY, operation_id TEXT UNIQUE, media_type TEXT NOT NULL, data BLOB NOT NULL)""")

    def put(self, data, media_type, *, operation_id=None):
        if (not isinstance(data, bytes) or not 0 < len(data) <= MAX_ARTIFACT_BYTES
                or not isinstance(media_type, str) or not re.fullmatch(r"[a-z0-9.+-]+/[a-z0-9.+-]+", media_type)):
            raise CommandError("invalid_cache_artifact", "需要有效的文件类型和不超过 10 MiB 的内容")
        with database_connection(self.home) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.initialize(db)
            prior = db.execute("SELECT ref, media_type, data FROM role_task_cache WHERE operation_id=?",
                               (operation_id,)).fetchone()
            if prior:
                if prior[1:] != (media_type, data):
                    raise CommandError("operation_conflict", "缓存操作标识已用于其他内容")
                ref = prior[0]
            else:
                ref = "cache:" + uuid.uuid4().hex
                db.execute("INSERT INTO role_task_cache VALUES(?,?,?,?)", (ref, operation_id, media_type, data))
        return {"cache_ref":ref, "media_type":media_type, "byte_length":len(data)}

    def read(self, ref):
        if not isinstance(ref, str) or not re.fullmatch(r"cache:[0-9a-f]{32}", ref):
            raise CommandError("invalid_cache_ref", "需要有效的缓存引用")
        with database_connection(self.home) as db, db:
            self.initialize(db)
            row = db.execute("SELECT data, media_type FROM role_task_cache WHERE ref=?", (ref,)).fetchone()
        if not row:
            raise CommandError("cache_unavailable", "缓存引用已不可用")
        return row

    def clear(self, *, operation_id=None):
        with database_connection(self.home) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.initialize(db)
            db.execute("CREATE TABLE IF NOT EXISTS role_cache_clears(operation_id TEXT PRIMARY KEY, removed INTEGER NOT NULL)")
            previous = db.execute("SELECT removed FROM role_cache_clears WHERE operation_id=?", (operation_id,)).fetchone()
            if previous:
                return {"cleared":previous[0]}
            removed = db.execute("DELETE FROM role_task_cache").rowcount
            # Originals are published independently before their Archive records commit.
            for table in ("library_source_cache", "library_report_drafts"):
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    removed += db.execute(f"DELETE FROM {table}").rowcount
            if operation_id is not None:
                db.execute("INSERT INTO role_cache_clears VALUES(?,?)", (operation_id, removed))
            return {"cleared":removed}
