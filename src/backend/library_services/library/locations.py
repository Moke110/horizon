"""Independent Library locations, selected per project."""
import json
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from contextvars import ContextVar
from functools import cache
from pathlib import Path
from threading import RLock
from uuid import uuid4

from common import file_lock, read_json, write_json
from hostrun.agent_service import CommandError

KINDS = ("archive", "pedia")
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
    def __init__(self, project, *, settings_home=None):
        self.project = Path(project).resolve()
        settings_home = Path(settings_home).resolve() if settings_home is not None else self.project / ".horizon"
        self.settings = settings_home / "library-locations.json"
        self.legacy_settings = self.project / ".horizon" / "library-locations.json"
        self.guard = RLock()

    def _configured(self):
        try:
            settings = self.settings
            if not settings.exists() and not settings.is_symlink():
                settings = self.legacy_settings
            if settings.resolve() != settings:
                raise ValueError("linked Library settings")
            paths = json.loads(settings.read_text(encoding="utf-8"))
            if isinstance(paths, dict):
                paths.pop("writer-reference", None)
            if not isinstance(paths, dict) or any(
                key not in KINDS or not isinstance(value, str) or not value.strip()
                for key, value in paths.items()
            ):
                raise ValueError("invalid Library settings")
            return paths
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as error:
            raise CommandError("invalid_library_location", "无法读取存储目录设置") from error

    def _path(self, paths, kind):
        path = Path(paths.get(kind, self.project / "horizon-library" / kind))
        try:
            return (self.project / path).resolve()
        except (OSError, RuntimeError, ValueError) as error:
            raise CommandError("invalid_library_location", "无法解析存储目录") from error

    def _target(self, kind, paths):
        path = self._path(paths, kind)
        if path == self.project or not path.is_relative_to(self.project):
            raise CommandError("invalid_library_location", "请选择项目内的存储目录")
        for other in KINDS:
            if other != kind:
                neighbor = self._path(paths, other)
                if path.is_relative_to(neighbor) or neighbor.is_relative_to(path):
                    raise CommandError("invalid_library_location", "各存储目录不能相同或互相嵌套")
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

            # Stage beside the library, on its volume, so an interruption
            # never leaves initialization files in the selected directory.
            path.parent.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(prefix=".library-", dir=path.parent)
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
            raise CommandError("invalid_library_location", "该目录不是有效的同类存储，或无法打开") from error

    def active(self, kind):
        """Open a previously selected library without a full integrity scan."""
        with self.guard:
            path = self.path(kind)
            if not path.exists() or not any(path.iterdir()):
                return self.current(kind)
            try:
                return {"kind": kind, "path": str(path), "identity": self._read_identity(path, kind)}
            except (OSError, ValueError, sqlite3.Error) as error:
                raise CommandError("invalid_library_location", "无法打开已选择的存储目录") from error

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
                raise CommandError("invalid_library_location", "存储设置锁不能是链接")
            with file_lock(lock):
                yield

    def path(self, kind):
        return self._target(kind, self._configured())

    def current(self, kind):
        with self._locked():
            configured = self._configured()
            path = self._target(kind, configured)
            if kind in configured and not (path / DATABASE).is_file():
                raise CommandError("invalid_library_location", "已登记的存储目录等待连接。")
            return {"kind": kind, "path": str(path), "identity": self._open(path, kind)}

    def select(self, kind, directory, *, occupied):
        if not self.guard.acquire(blocking=False):
            raise CommandError("library_busy", "存储目录正在使用，请在任务结束后重试")
        try:
            with self._locked():
                if occupied():
                    raise CommandError("library_busy", "存储目录正在使用，请在任务结束后重试")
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

class PediaLocations(LibraryLocations):
    """User-level catalog and browsing selection for desktop encyclopedias."""

    def __init__(self, project, home):
        super().__init__(project, settings_home=home)
        self.home = Path(home).resolve()
        self.pedia_settings = self.home / "pedia-catalog.json"
        self.pedia_lock = self.home / "pedia-catalog.lock"
        self._pedia_read_scope = ContextVar("pedia_read_scope", default=None)
        self.archive_unavailable = None
        receipt = read_json(self.home / "storage-upgrade.json", {})
        imported = read_json(self.home / "storage-upgrade-archive.json", {})
        waiting = next((item["waiting_for"] for item in receipt.get("descriptors", [])
                        if item["id"] == "library-locations.json" and item.get("waiting_for")), None)
        if waiting or imported.get("path"):
            registered = self._configured().get("archive")
            completed = receipt.get("items", {}).get("library-locations.json", {}).get("status") == "complete"
            if waiting and not completed and (not registered or registered == waiting):
                self.archive_unavailable = waiting
            if registered and imported.get("path") == registered and not self.matches_archive_receipt(imported):
                self.archive_unavailable = registered

    def _disconnected_archive(self):
        return LibraryLocations(self.home / "unconnected-archive").current("archive")

    def matches_archive_receipt(self, migrated):
        path = Path(migrated["path"])
        try:
            return path.resolve() == path and self._read_identity(path, "archive") == migrated.get("identity")
        except (OSError, ValueError, sqlite3.Error):
            return False

    def _target(self, kind, paths):
        if kind == "archive":
            migrated = read_json(self.home / "storage-upgrade-archive.json", {})
            if migrated.get("path") and migrated["path"] == paths.get("archive"):
                if not self.matches_archive_receipt(migrated):
                    raise CommandError("invalid_library_location", "原资料库不可用。")
                return Path(migrated["path"])
        return super()._target(kind, paths)

    @property
    def _workspace_journal(self):
        return self.home / "workspace-provision.json"

    def _recover_workspace(self, transaction):
        registry = read_json(self.home / "workspaces.json", {})
        if registry.get("provision_token") != transaction["token"]:
            write_json(self.pedia_settings, transaction["previous"])
            item = transaction.get("pedia")
            if item is not None:
                self._discard_unregistered_pedia(item)
        self._workspace_journal.unlink(missing_ok=True)

    def _discard_unregistered_pedia(self, item):
        path = Path(item["path"])
        if path.resolve() != path:
            return
        destination = path / DATABASE
        if destination.exists():
            try:
                identity = self._read_identity(path, "pedia")
            except ValueError:
                # The destination no longer identifies the staged Pedia.
                identity = None
            if identity == item["identity"]:
                destination.unlink()
        from library.pedia_roots import METADATA
        metadata = path / METADATA
        if path == self.pedia_root / item["identity"] and metadata.is_file() and not metadata.is_symlink():
            value = read_json(metadata, {})
            if isinstance(value, dict) and value.get("identity") == item["identity"]:
                metadata.unlink()
        stage = path / (".pedia-" + item["identity"])
        stage.unlink(missing_ok=True)
        stage.with_name(stage.name + "-journal").unlink(missing_ok=True)
        self._remove_empty_managed_directory(path, item["identity"])

    def _remove_empty_managed_directory(self, path, identity):
        if path == self.pedia_root / identity and path.is_dir() and not any(path.iterdir()):
            path.rmdir()

    def _catalog(self, *, writing=False):
        self._finish_pedia_delete()
        transaction = read_json(self._workspace_journal)
        if transaction is not None:
            try:
                self._recover_workspace(transaction)
            except (OSError, sqlite3.Error) as error:
                if writing:
                    raise OSError("Workspace provisioning recovery is still pending") from error
                registry = read_json(self.home / "workspaces.json", {})
                if registry.get("provision_token") != transaction["token"]:
                    return transaction["previous"]
        return read_json(self.pedia_settings, {"entries": [], "selected": None})

    def catalog(self):
        with self.guard, file_lock(self.pedia_lock):
            return self._catalog()["entries"]

    def workspace_catalog(self, workspaces):
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog()
            entries = catalog["entries"]
            assignments = catalog.get("workspaces", {})
            return entries, {
                workspace: [entry for entry in entries if entry["identity"] in assignments.get(workspace, ())]
                for workspace in workspaces
            }

    def active_pedias(self, workspace):
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog()
            identities = catalog.get("workspaces", {}).get(workspace, [])
            return [item for item in catalog["entries"] if item["identity"] in identities]

    def restore_workspace_pedias(self, workspace, pedias):
        identities = sorted({item["identity"] for item in pedias})
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog(writing=True)
            workspaces = catalog.setdefault("workspaces", {})
            identities = [item for item in identities if item not in catalog.get("deleted_ids", [])]
            if workspaces.get(workspace, []) != identities:
                workspaces[workspace] = identities
                write_json(self.pedia_settings, catalog)

    def set_pedia_active(self, workspace, identity, active):
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog(writing=True)
            if not workspace or not any(item["identity"] == identity for item in catalog["entries"]):
                raise CommandError("invalid_pedia", "请选择工作区和百科")
            workspaces = catalog.setdefault("workspaces", {})
            identities = set(workspaces.get(workspace, []))
            if active:
                identities.add(identity)
            else:
                identities.discard(identity)
            workspaces[workspace] = sorted(identities)
            write_json(self.pedia_settings, catalog)

    @contextmanager
    def read_pedia(self, identity):
        scope = self._pedia_read_scope.set(identity)
        try:
            yield
        finally:
            self._pedia_read_scope.reset(scope)

    @property
    def pedia_root(self):
        root = read_json(self.pedia_settings, {}).get("root")
        return Path(root) if root else self.home / "horizon-knowledge-bases"

    def initialize_root(self):
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog(writing=True)
            if not catalog.get("root"):
                write_json(self.pedia_settings, {**catalog, "root": str(self.pedia_root)})

    def migrate_pedia_root(self, directory):
        from library.pedia_roots import migrate

        with self.guard, file_lock(self.pedia_lock):
            return migrate(self, self._catalog(writing=True), directory)

    def preview_pedia_root(self, directory):
        from library.pedia_roots import connect

        with self.guard, file_lock(self.pedia_lock):
            return connect(self, self._catalog(), directory)

    def connect_pedia_root(self, directory, revision, choices):
        from library.pedia_roots import connect

        if not isinstance(revision, str):
            raise CommandError("pedia_root_changed", "请先预览知识库目录。")
        with self.guard, file_lock(self.pedia_lock):
            return connect(self, self._catalog(writing=True), directory, revision=revision, choices=choices)

    def delete_pedia(self, identity):
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog(writing=True)
            entry = next((item for item in catalog["entries"] if item["identity"] == identity), None)
            if entry is None:
                raise CommandError("invalid_pedia", "所选知识库不存在。")
            path = Path(entry["path"])
            self.check_database(path)
            if self._read_identity(path, "pedia") != identity:
                raise CommandError("invalid_pedia", "知识库身份已变化。")
            entries = [item for item in catalog["entries"] if item != entry]
            selected = catalog.get("selected")
            if selected == identity:
                selected = entries[0]["identity"] if entries else None
            workspaces = {key: [item for item in ids if item != identity]
                          for key, ids in catalog.get("workspaces", {}).items()}
            # Keep the deletion intent until both the file and catalog are committed.
            write_json(self.home / "pedia-delete.json", {"entry": entry, "catalog": {
                **catalog, "entries": entries, "selected": selected, "workspaces": workspaces,
                "deleted_ids": [*catalog.get("deleted_ids", []), identity],
            }})
            self._finish_pedia_delete()

    def _finish_pedia_delete(self):
        journal = self.home / "pedia-delete.json"
        pending = read_json(journal)
        if pending is not None:
            self._discard_unregistered_pedia(pending["entry"])
            write_json(self.pedia_settings, pending["catalog"])
            journal.unlink()

    def create_pedia(self, name, directory=None, visibility="private"):
        self.home.mkdir(parents=True, exist_ok=True)
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog(writing=True)
            with self._new_pedia(catalog, name, directory, visibility) as item:
                write_json(self.pedia_settings, {
                    **catalog, "entries": [*catalog["entries"], item], "selected": item["identity"],
                })
                return item

    def provision_workspace(self, workspace, identities, *, name, pedia_path=None, create_pedia=False, register):
        """Use the workspace registry replacement as the commit marker for the catalog."""
        self.home.mkdir(parents=True, exist_ok=True)
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog(writing=True)
            if (not isinstance(identities, list)
                    or any(not isinstance(identity, str) for identity in identities)
                    or not set(identities) <= {item["identity"] for item in catalog["entries"]}):
                raise CommandError("invalid_pedia", "请选择有效的知识库")
            transaction = {"token": uuid4().hex, "previous": catalog}

            def prepare(item=None):
                if item is not None:
                    transaction["pedia"] = item
                write_json(self._workspace_journal, transaction)

            entries = list(catalog["entries"])
            selected = set(identities)
            try:
                if not create_pedia and pedia_path is None:
                    prepare()
                else:
                    with self._new_pedia(catalog, name, pedia_path, "private", prepare=prepare) as item:
                        entries.append(item)
                        selected.add(item["identity"])
                write_json(self.pedia_settings, {
                    **catalog, "entries": entries,
                    "workspaces": {**catalog.get("workspaces", {}), workspace: sorted(selected)},
                })
                register(transaction['token'])
            except Exception:
                if self._workspace_journal.exists():
                    try:
                        self._recover_workspace(transaction)
                    except (OSError, sqlite3.Error):
                        # A locked file can be recovered on the next catalog access.
                        pass
                raise
            try:
                self._workspace_journal.unlink()
            except OSError:
                # The registry already records the commit; recovery only removes the journal.
                pass

    @contextmanager
    def _new_pedia(self, catalog, name, directory, visibility, *, prepare=None):
        if not isinstance(name, str) or not name.strip() or visibility != "private":
            raise CommandError("invalid_pedia", "请输入百科名称并选择私人")
        identity = uuid4().hex
        managed = directory is None
        if managed:
            directory = str(self.pedia_root / identity)
        if not isinstance(directory, str) or not Path(directory).is_absolute():
            raise CommandError("invalid_pedia", "请选择本地目录")
        directory_created = False
        try:
            path = Path(directory).resolve()
            if managed and path != Path(directory):
                raise ValueError("linked managed encyclopedia directory")
            if any((parent / DATABASE).exists() for parent in path.parents):
                raise ValueError("nested Library directory")
            if self.home.is_relative_to(path) or any(
                Path(item["path"]).is_relative_to(path) or path.is_relative_to(item["path"])
                for item in catalog["entries"]
            ):
                raise ValueError("directory overlaps an existing encyclopedia")
            path.mkdir(parents=True, exist_ok=not managed)
            directory_created = managed
            if any(path.iterdir()):
                raise ValueError("directory is not empty")
            item = {"kind": "pedia", "name": name.strip(), "path": str(path),
                    "identity": identity, "visibility": visibility}
            if prepare is not None:
                prepare(item)
            stage = path / (".pedia-" + identity)
            stage.touch(exist_ok=False)
            try:
                with closing(sqlite3.connect(stage)) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    _initialize_schema(db, "pedia")
                    db.execute("INSERT INTO library_identity VALUES (?, ?)", ("pedia", identity))
                destination = path / DATABASE
                os.rename(stage, destination)
                if managed:
                    from library.pedia_roots import record_metadata
                    try:
                        record_metadata(item)
                    except OSError:
                        self._discard_unregistered_pedia(item)
                        raise
            finally:
                Path(stage).unlink(missing_ok=True)
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
            if directory_created:
                self._remove_empty_managed_directory(path, identity)
            message = "无法在知识库根目录创建知识库" if managed else "请选择空目录，且目录不能与已有存储目录重叠"
            raise CommandError("invalid_pedia", message) from error
        try:
            yield item
        except Exception:
            self._discard_unregistered_pedia(item)
            raise

    def rename_pedia(self, identity, name):
        if not isinstance(name, str) or not name.strip():
            raise CommandError("invalid_pedia", "请输入百科名称")
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog(writing=True)
            item = next((entry for entry in catalog["entries"] if entry["identity"] == identity), None)
            if item is None:
                raise CommandError("invalid_pedia", "原百科条目不可用")
            old = {**item}
            item["name"] = name.strip()
            path = Path(item["path"])
            managed = path.name == identity and path.is_dir() and path.resolve() == path
            if managed:
                from library.pedia_roots import record_metadata
                record_metadata(item)
            try:
                write_json(self.pedia_settings, catalog)
            except OSError:
                if managed:
                    record_metadata(old)
                raise
            return item

    @staticmethod
    def _missing_reason(entry):
        directory = Path(entry["path"])
        try:
            directory.stat()
        except FileNotFoundError:
            return "知识库目录缺失"
        except OSError:
            return None
        try:
            (directory / DATABASE).lstat()
        except FileNotFoundError:
            return "知识库数据库文件缺失"
        except OSError:
            return None
        return None

    def missing_pedia(self, identity=None):
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog()
            owner = catalog.get("selected") if identity is None else identity
            entry = next((row for row in catalog["entries"] if row["identity"] == owner), None)
            if entry and (reason := self._missing_reason(entry)):
                return {"identity": owner, "path": entry["path"], "reason": reason}

    def forget_missing_pedia(self, identity):
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog(writing=True)
            entry = next((row for row in catalog["entries"] if row["identity"] == identity), None)
            if not entry or not self._missing_reason(entry):
                raise CommandError("invalid_pedia", "知识库登记已变化，请重新选择。")
            catalog["entries"].remove(entry)
            if catalog["selected"] == identity:
                catalog["selected"] = None
            for ids in catalog.get("workspaces", {}).values():
                if identity in ids:
                    ids.remove(identity)
            catalog.setdefault("deleted_ids", []).append(identity)
            write_json(self.pedia_settings, catalog)

    def browse_pedia(self, identity):
        with self.guard, file_lock(self.pedia_lock):
            catalog = self._catalog(writing=True)
            item = next((item for item in catalog["entries"] if item["identity"] == identity), None)
            if item is None:
                raise CommandError("invalid_pedia", "原百科条目不可用")
            try:
                if self._read_identity(Path(item["path"]), "pedia") != identity:
                    raise ValueError("incorrect encyclopedia identity")
                write_json(self.pedia_settings, {**catalog, "selected": identity})
            except (OSError, ValueError, sqlite3.Error) as error:
                raise CommandError("invalid_pedia", "原百科条目不可用") from error
            return item

    def select(self, kind, directory, *, occupied):
        if kind == "archive" and self.archive_unavailable:
            migrated = read_json(self.home / "storage-upgrade-archive.json", {})
            previous = migrated.get("path")
            if (not previous or Path(previous) != Path(self.archive_unavailable)
                    or not isinstance(directory, (str, Path)) or self._path({"archive": directory}, "archive") == Path(previous)):
                raise CommandError("invalid_library_location", "旧资料库等待连接，恢复后再更改位置。")
        if kind == "pedia":
            raise CommandError("invalid_pedia", "请从百科目录选择要浏览的百科")
        selected = super().select(kind, directory, occupied=occupied)
        if kind == "archive":
            self.archive_unavailable = None
        return selected

    def _selected_pedia(self):
        with file_lock(self.pedia_lock):
            catalog = self._catalog()
        explicit = self._pedia_read_scope.get()
        identity = catalog["selected"] if explicit is None else explicit
        return next((item for item in catalog["entries"] if item["identity"] == identity), None)

    def path(self, kind):
        if kind == "archive" and self.archive_unavailable:
            return Path(self._disconnected_archive()["path"])
        return Path(self.current(kind)["path"]) if kind == "pedia" else super().path(kind)

    def current(self, kind):
        if kind == "archive" and self.archive_unavailable:
            return self._disconnected_archive()
        if kind != "pedia":
            return super().current(kind)
        with self.guard:
            item = self._selected_pedia()
            if item is not None:
                try:
                    if self._read_identity(Path(item["path"]), "pedia") == item["identity"]:
                        return item
                except (OSError, ValueError, sqlite3.Error):
                    pass
            if self._pedia_read_scope.get() is not None:
                raise CommandError("invalid_pedia", "原百科条目不可用")
            return LibraryLocations(self.home / "empty-pedia").current(kind)

    def active(self, kind):
        return self.current(kind) if kind == "pedia" else super().active(kind)
