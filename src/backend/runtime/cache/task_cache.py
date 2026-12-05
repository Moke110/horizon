"""Temporary task artifacts shared by Horizon roles."""
import base64
import hashlib
import os
import tempfile
from pathlib import Path
import re
import uuid

from hostrun.agent_service import CommandError
from hostrun.managed_database import database_connection
from library.archive.archive_documents import EXTENSIONS

MAX_ARTIFACT_BYTES = 10 * 1024 * 1024


def strict_staging_root(workspace, task_id):
    if not isinstance(task_id,str) or not re.fullmatch(r'[a-zA-Z0-9-]+', task_id):
        raise CommandError('invalid_cache_path', '严格模式的会话标识无效。')
    root = Path(workspace).resolve() / '.horizon' / 'strict' / task_id
    if root.resolve() != root:
        raise CommandError('invalid_cache_path', '严格模式的暂存目录不可重定向。')
    return root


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
    def __init__(self, home, *, task=None):
        self.home = home
        self.directory = ""
        self._task = task or {}
        if task and task.get("workspace"):
            base = Path(task["workspace"])
            if task.get("workspace_storage"):
                self.home = base / ".horizon"
                root = self.home / "cache"
            else:
                root = base / ".horizon-agent"
            directory = root / task["cache_directory"]
            if directory.parent != root or directory.resolve() != directory:
                raise CommandError("invalid_cache_path", "会话缓存路径不可用")
            self.directory = str(directory)

    @staticmethod
    def initialize(db):
        db.execute("""CREATE TABLE IF NOT EXISTS role_task_cache(
            ref TEXT PRIMARY KEY, operation_id TEXT UNIQUE, media_type TEXT NOT NULL, data BLOB NOT NULL)""")
        db.execute("CREATE TABLE IF NOT EXISTS role_cache_owners(ref TEXT PRIMARY KEY, directory TEXT NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS role_cache_originals(
            ref TEXT PRIMARY KEY, sha256 TEXT NOT NULL)""")

    def put(self, data, media_type, *, operation_id=None, file_backed=False):
        if (not isinstance(data, bytes) or not 0 < len(data) <= MAX_ARTIFACT_BYTES
                or not isinstance(media_type, str) or not re.fullmatch(r"[a-z0-9.+-]+/[a-z0-9.+-]+", media_type)):
            raise CommandError("invalid_cache_artifact", "需要有效的文件类型和不超过 10 MiB 的内容")
        with database_connection(self.home) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.initialize(db)
            if self.directory and operation_id:
                operation_id = self.directory + ":" + operation_id
            prior = db.execute("SELECT ref, media_type, data FROM role_task_cache WHERE operation_id=?",
                               (operation_id,)).fetchone()
            if prior:
                if prior[1:] != (media_type, data):
                    raise CommandError("operation_conflict", "缓存操作标识已用于其他内容")
                ref = prior[0]
            else:
                ref = "cache:" + uuid.uuid4().hex
                db.execute("INSERT INTO role_task_cache VALUES(?,?,?,?)", (ref, operation_id, media_type, data))
                db.execute("INSERT INTO role_cache_owners VALUES (?,?)", (ref,self.directory))
            receipt = {"cache_ref":ref, "media_type":media_type, "byte_length":len(data)}
            if (file_backed or self.directory) and (media_type in EXTENSIONS or self.directory):
                path = self._original_path(ref, media_type)
                path.parent.mkdir(parents=True, exist_ok=True)
                if not path.exists():
                    descriptor, staged = tempfile.mkstemp(dir=path.parent)
                    try:
                        with os.fdopen(descriptor, "wb") as output:
                            output.write(data)
                        os.replace(staged, path)
                    finally:
                        Path(staged).unlink(missing_ok=True)
                digest = hashlib.sha256(data).hexdigest()
                db.execute("INSERT OR IGNORE INTO role_cache_originals VALUES(?, ?)", (ref, digest))
                receipt.update(file_path=str(path), sha256=digest)
        return receipt

    def _original_paths(self, ref, media_type):
        root = Path(self.directory) if self.directory else Path(self.home).absolute() / "task-originals"
        roots = [root]
        if self.directory and self._task.get('task_id'):
            strict = self._task.get('precision') == 'strict'
            try:
                strict_root = strict_staging_root(self._task['workspace'], self._task.get('storage_task_id', self._task['task_id'])) / 'cache'
            except CommandError:
                if strict:
                    raise
            else:
                if strict:
                    roots.insert(0,strict_root)
                else:
                    roots.append(strict_root)
                identity = self._task.get('storage_task_id', self._task['task_id'])
                legacy_root = Path(self._task['workspace']).resolve() / 'tmp' / identity / 'cache'
                if legacy_root.resolve() == legacy_root:
                    roots.append(legacy_root)
        paths = [root / (ref[6:] + "." + EXTENSIONS.get(media_type,"bin")) for root in roots]
        if any(path.resolve() != path for path in paths):
            raise CommandError("invalid_cache_path", "缓存原件路径不可用")
        return paths

    def _original_path(self, ref, media_type):
        return self._original_paths(ref,media_type)[0]

    def original_for_handoff(self, supplied):
        if not isinstance(supplied, str) or not supplied.strip():
            raise CommandError("invalid_cache_path", "需要共享缓存中的本地原件路径")
        path = Path(supplied)
        if not re.fullmatch(r"[0-9a-f]{32}", path.stem):
            raise CommandError("invalid_cache_path", "需要共享缓存中的本地原件路径")
        ref = "cache:" + path.stem
        with database_connection(self.home) as db:
            self.initialize(db)
            row = db.execute("""SELECT media_type, sha256 FROM role_task_cache
                JOIN role_cache_originals USING(ref) LEFT JOIN role_cache_owners USING(ref)
                WHERE ref=? AND coalesce(directory,'')=?""", (ref,self.directory)).fetchone()
        if not row or path not in self._original_paths(ref, row[0]):
            raise CommandError("invalid_cache_path", "只能提交已交接的缓存原件")
        return path, row[1]

    def read(self, ref):
        if not isinstance(ref, str) or not re.fullmatch(r"cache:[0-9a-f]{32}", ref):
            raise CommandError("invalid_cache_ref", "需要有效的缓存引用")
        with database_connection(self.home) as db, db:
            self.initialize(db)
            row = db.execute("SELECT data, media_type FROM role_task_cache LEFT JOIN role_cache_owners USING(ref) WHERE ref=? AND coalesce(directory,'')=?", (ref,self.directory)).fetchone()
        if not row:
            raise CommandError("cache_unavailable", "缓存引用已不可用")
        return row

    def clear(self, *, operation_id=None):
        with database_connection(self.home) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.initialize(db)
            db.execute("CREATE TABLE IF NOT EXISTS role_cache_clears(operation_id TEXT PRIMARY KEY, removed INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS role_cache_pending_unlinks(ref TEXT PRIMARY KEY, media_type TEXT NOT NULL)")
            if self.directory and operation_id:
                operation_id = self.directory + ":" + operation_id
            previous = db.execute("SELECT removed FROM role_cache_clears WHERE operation_id=?", (operation_id,)).fetchone()
            if previous:
                removed = previous[0]
            else:
                db.execute("CREATE TEMP TABLE clearing_refs AS SELECT ref FROM role_task_cache LEFT JOIN role_cache_owners USING(ref) WHERE coalesce(directory,'')=?", (self.directory,))
                db.execute("""INSERT INTO role_cache_pending_unlinks
                    SELECT ref, media_type FROM role_task_cache JOIN role_cache_originals USING(ref) JOIN clearing_refs USING(ref)""")
                db.execute("DELETE FROM role_cache_originals WHERE ref IN (SELECT ref FROM clearing_refs)")
                removed = db.execute("DELETE FROM role_task_cache WHERE ref IN (SELECT ref FROM clearing_refs)").rowcount
                # Published documents and reports have their own durable originals.
                for table in ("library_source_cache", "library_report_drafts"):
                    if not self.directory and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                        removed += db.execute(f"DELETE FROM {table}").rowcount
                if operation_id is not None:
                    db.execute("INSERT INTO role_cache_clears VALUES(?,?)", (operation_id, removed))

        # Invalidate all capabilities before unlinking files. A retry resumes this queue
        # even if the clear receipt already committed or a file was held open on Windows.
        with database_connection(self.home) as db, db:
            db.execute("BEGIN IMMEDIATE")
            pending = db.execute("SELECT ref, media_type FROM role_cache_pending_unlinks LEFT JOIN role_cache_owners USING(ref) WHERE coalesce(directory,'')=?", (self.directory,)).fetchall()
            for ref, media_type in pending:
                try:
                    for path in self._original_paths(ref,media_type):
                        path.unlink(missing_ok=True)
                except (OSError, CommandError):
                    continue
                db.execute("DELETE FROM role_cache_owners WHERE ref=?", (ref,))
                db.execute("DELETE FROM role_cache_pending_unlinks WHERE ref=?", (ref,))
        return {"cleared": removed}
