"""Independent Library locations, selected per project."""
import json
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from functools import cache
from pathlib import Path
from threading import RLock
from uuid import uuid4

from common import file_lock, write_json
from hostrun.agent_service import CommandError

KINDS = ("archive", "pedia", "writer-reference")
DATABASE = "library.sqlite3"


def _initialize_schema(db, kind):
    db.execute("CREATE TABLE library_identity (kind TEXT NOT NULL, identity TEXT NOT NULL)")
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


def _table_columns(db, table):
    return {row[1] for row in db.execute("SELECT * FROM pragma_table_info(?)", (table,))}


@cache
def _required_schema(kind):
    with closing(sqlite3.connect(":memory:")) as db:
        _initialize_schema(db, kind)
        return {
            table: _table_columns(db, table)
            for (table,) in db.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        }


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

    def _read_identity(self, path, kind, *, full=False):
        self.check_database(path)
        with closing(sqlite3.connect((path / DATABASE).as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT kind, identity FROM library_identity LIMIT 2").fetchall()
            if len(rows) != 1 or rows[0][0] != kind or not isinstance(rows[0][1], str) or not rows[0][1]:
                raise ValueError("incorrect Library identity")
            if full:
                if (db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
                        or db.execute("PRAGMA journal_mode").fetchone() != ("delete",)):
                    raise ValueError("corrupt Library")
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
                if any(table not in tables or not columns <= _table_columns(db, table)
                       for table, columns in _required_schema(kind).items()):
                    raise ValueError("incomplete Library schema")
            return rows[0][1]

    def _open(self, path, kind):
        try:
            if any((parent / DATABASE).exists()
                   for parent in path.parents if parent.is_relative_to(self.project)):
                raise ValueError("nested Library directory")
            if path.exists() and any(path.iterdir()):
                for original in (path / "originals", path / "originals" / "documents", path / "originals" / "reports"):
                    if original.resolve() != original:
                        raise ValueError("linked original directory")
                return self._read_identity(path, kind, full=True)

            # Stage under the locked settings directory, so an interruption
            # never leaves initialization files in the selected directory.
            handle, temporary = tempfile.mkstemp(prefix=".library-", dir=self.settings.parent)
            os.close(handle)
            try:
                with closing(sqlite3.connect(temporary)) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    _initialize_schema(db, kind)
                    identity = uuid4().hex
                    db.execute("INSERT INTO library_identity VALUES (?, ?)", (kind, identity))
                path.mkdir(parents=True, exist_ok=True)
                if any(path.iterdir()):
                    raise ValueError("Library directory changed during initialization")
                os.rename(temporary, path / DATABASE)
                return identity
            finally:
                Path(temporary).unlink(missing_ok=True)
        except (OSError, ValueError, sqlite3.Error) as error:
            raise CommandError("invalid_library_location", "该目录不是有效的同类图书馆，或无法打开") from error

    def active(self, kind):
        """Open a previously selected library without a full integrity scan."""
        with self.guard:
            path = self.path(kind)
            if not path.exists() or not any(path.iterdir()):
                return self.current(kind)
            try:
                return {"kind": kind, "path": str(path), "identity": self._read_identity(path, kind)}
            except (OSError, ValueError, sqlite3.Error) as error:
                raise CommandError("invalid_library_location", "无法打开已选择的图书馆") from error

    @staticmethod
    def check_database(path, *, name=DATABASE, missing_ok=False):
        database = path / name
        if (database.resolve() != database or
                (database.exists() and (not database.is_file() or database.stat().st_nlink != 1))
                or (not database.exists() and not missing_ok)):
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


class LibraryConnection(sqlite3.Connection):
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
