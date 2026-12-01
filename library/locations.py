"""Independent Library locations, selected per project."""
import json
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path
from threading import RLock
from uuid import uuid4

from common import file_lock, write_json
from hostrun.agent_service import CommandError

KINDS = ("archive", "pedia", "writer-reference")
DATABASE = "library.sqlite3"


class LibraryLocations:
    def __init__(self, project):
        self.project = Path(project).resolve()
        self.settings = self.project / ".horizon" / "library-locations.json"
        self.guard = RLock()

    def _configured(self):
        try:
            if self.settings.resolve() != self.settings:
                raise ValueError("linked Library settings")
            paths = json.loads(self.settings.read_text(encoding="utf-8"))
            if not isinstance(paths, dict) or any(
                key not in KINDS or not isinstance(value, str) or not value.strip()
                for key, value in paths.items()
            ):
                raise ValueError("invalid Library settings")
            return paths
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as error:
            raise CommandError("invalid_library_location", "无法读取图书馆目录设置") from error

    def _path(self, paths, kind):
        path = Path(paths.get(kind, self.project / "horizon-library" / kind))
        try:
            return (self.project / path).resolve()
        except (OSError, RuntimeError, ValueError) as error:
            raise CommandError("invalid_library_location", "无法解析图书馆目录") from error

    def _target(self, kind, paths):
        path = self._path(paths, kind)
        if path == self.project or not path.is_relative_to(self.project):
            raise CommandError("invalid_library_location", "请选择项目内的图书馆目录")
        for other in KINDS:
            if other != kind:
                neighbor = self._path(paths, other)
                if path.is_relative_to(neighbor) or neighbor.is_relative_to(path):
                    raise CommandError("invalid_library_location", "三个图书馆目录不能相同或互相嵌套")
        return path

    def _open(self, path, kind):
        database = path / DATABASE
        try:
            if any((parent / DATABASE).exists()
                   for parent in path.parents if parent.is_relative_to(self.project)):
                raise ValueError("nested Library directory")
            if path.exists() and any(path.iterdir()):
                self.check_database(path)
                for original in (path / "originals", path / "originals" / "documents", path / "originals" / "reports"):
                    if original.resolve() != original:
                        raise ValueError("linked original directory")
                with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
                    row = db.execute("SELECT kind, identity FROM library_identity").fetchone()
                    if (row is None or row[0] != kind or not row[1]
                            or db.execute("PRAGMA quick_check").fetchone() != ("ok",)
                            or db.execute("PRAGMA journal_mode").fetchone() != ("delete",)):
                        raise ValueError("incorrect or corrupt Library")
                    if kind == "archive":
                        db.execute("SELECT source_id, record FROM library_archive_sources LIMIT 0")
                        db.execute("SELECT report_id, record FROM library_archive_reports LIMIT 0")
                    elif kind == "pedia":
                        for table, columns in (("knowledge_cards", "card_id, result"), ("frontiers", "frontier_id, result"),
                                               ("hpedia_questions", "question_id, result"), ("frontier_progress", "progress_id, result"),
                                               ("hpedia_identities", "body, prefix"), ("hpedia_deleted", "id, version")):
                            db.execute(f"SELECT {columns} FROM {table} LIMIT 0")
                    elif kind == "writer-reference":
                        from library.writer_reference import writer_reference
                        writer_reference.validate(db)
                    return row[1]
            path.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(prefix=".library-", dir=path)
            os.close(handle)
            try:
                with closing(sqlite3.connect(temporary)) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    identity = uuid4().hex
                    db.execute("CREATE TABLE library_identity (kind TEXT NOT NULL, identity TEXT NOT NULL)")
                    db.execute("INSERT INTO library_identity VALUES (?, ?)", (kind, identity))
                    if kind == "archive":
                        from library.archive.archive_sources import ArchiveSources
                        from library.archive.archive_reports import ArchiveReports
                        from library.archive.archive_documents import ArchiveDocuments
                        ArchiveSources.create_table(db)
                        ArchiveReports.initialize(db)
                        ArchiveDocuments.initialize(db)
                    elif kind == "pedia":
                        from library.pedia.database import initialize_pedia
                        initialize_pedia(db)
                    elif kind == "writer-reference":
                        from library.writer_reference import writer_reference
                        writer_reference.initialize(db, legacy=False)
                os.link(temporary, database)
                return identity
            finally:
                Path(temporary).unlink()
        except (OSError, ValueError, sqlite3.Error) as error:
            raise CommandError("invalid_library_location", "该目录不是有效的同类图书馆，或无法打开") from error

    @staticmethod
    def check_database(path):
        database = path / DATABASE
        if not database.is_file() or database.resolve() != database or database.stat().st_nlink != 1:
            raise ValueError("missing or linked database")
        for suffix in ("-journal", "-shm", "-wal"):
            sidecar = database.with_name(database.name + suffix)
            if sidecar.resolve() != sidecar or (sidecar.exists() and sidecar.stat().st_nlink != 1):
                raise ValueError("linked database sidecar")

    @contextmanager
    def _locked(self):
        with self.guard:
            if self.settings.parent.resolve() != self.settings.parent:
                raise CommandError("invalid_library_location", "项目设置目录不能是链接")
            self.settings.parent.mkdir(parents=True, exist_ok=True)
            lock = self.settings.with_suffix(".lock")
            if lock.resolve() != lock or (lock.exists() and lock.stat().st_nlink != 1):
                raise CommandError("invalid_library_location", "图书馆设置锁不能是链接")
            with file_lock(lock):
                yield

    def path(self, kind):
        return self._target(kind, self._configured())

    def current(self, kind):
        with self._locked():
            path = self._target(kind, self._configured())
            return {"kind": kind, "path": str(path), "identity": self._open(path, kind)}

    def select(self, kind, directory, *, occupied):
        if not self.guard.acquire(blocking=False):
            raise CommandError("library_busy", "图书馆正在使用，请在任务结束后重试")
        try:
            with self._locked():
                if occupied():
                    raise CommandError("library_busy", "图书馆正在使用，请在任务结束后重试")
                paths = {**self._configured(), kind: directory}
                path = self._target(kind, paths)
                identity = self._open(path, kind)
                write_json(self.settings, {**paths, kind: str(path)})
                return {"kind": kind, "path": str(path), "identity": identity}
        finally:
            self.guard.release()


class ArchiveConnection(sqlite3.Connection):
    archive_schema = "library_archive"
    pedia_schema = "library_pedia"


def archive_execute(db, sql, parameters=()):
    """Resolve Archive table names without resolving legacy tables in main."""
    return db.execute(sql.replace("{archive}", getattr(db, "archive_schema", "main")), parameters)


def archive_executemany(db, sql, parameters):
    return db.executemany(sql.replace("{archive}", getattr(db, "archive_schema", "main")), parameters)

def connected_archive_references(db, item):
    sources = item["source_ids"]
    if not hasattr(db, "archive_schema"):
        return sources
    identity = archive_execute(db, "SELECT identity FROM {archive}.library_identity").fetchone()[0]
    bindings = item.get("source_libraries", {})
    return [source_id for source_id in sources if bindings.get(source_id) == identity]
