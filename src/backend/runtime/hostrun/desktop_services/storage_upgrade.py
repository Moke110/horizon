"""Read-only discovery and verified, resumable desktop storage upgrade."""
from contextlib import ExitStack, closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from common import file_lock, read_json, write_json
from hostrun.agent_service import AgentService, CommandError
from hostrun.workspace_home import check_workspace_home
from hostrun.desktop_services.workspace_identity import _tables
from library.confirmations import (
    CONFIRMATION_DATABASE, CONFIRMATION_TABLES, initialize_confirmation_database,
)
from library.locations import DATABASE, LibraryLocations, PediaLocations
from library.pedia_roots import _copy as copy_pedia, _verified_snapshot


CONFIG_FILES = (
    "agent/model.json", "agent/pi/auth.json", "agent/pi/settings.json", "install/config.json",
    "layout.json", "library-locations.json", "electron-profile/appearance.json",
)
SQLITE = "horizon.sqlite3"
SESSION_FILTERS = {
    "agent_tasks": ("task_id", "tasks"),
    "agent_turns": ("task_id", "tasks"),
    "agent_children": ("task_id", "tasks"),
    "agent_trace": ("turn_id", "turns"),
    "agent_deliveries": ("task_id", "tasks"),
    "strict_delivery_candidates": ("turn_id", "turns"),
    "strict_delivery_audits": ("child_id", "reviews"),
    "strict_delivery_rebuilds": ("child_id", "reviews"),
    "strict_delivery_update_decisions": ("child_id", "reviews"),
    "strict_delivery_review_basis": ("child_id", "reviews"),
    "strict_delivery_suggestion_decisions": ("candidate_id", "reviews"),
    "role_task_cache": ("ref", "cache"),
    "role_cache_originals": ("ref", "cache"),
    "role_cache_owners": ("ref", "cache"),
    "role_cache_pending_unlinks": ("ref", "cache"),
    "article_reviews": ("review_id", "children"),
}


def _present(path):
    return path.is_file() and path.resolve() == path


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


@contextmanager
def _snapshot(path):
    if not _present(path):
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite 完整性校验失败")
        yield db


def _copy_file(source, target):
    if not _present(source) or target.resolve() != target:
        raise ValueError("源文件或目标目录是链接或已失联")
    digest = _sha(source)
    if target.exists():
        if not _present(target) or _sha(target) != digest:
            raise FileExistsError("目标存在其他内容，已保留目标文件")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, prefix=".horizon-upgrade-", delete=False) as stream:
        pending = Path(stream.name)
    try:
        with pending.open("wb") as stream, source.open("rb") as data:
            shutil.copyfileobj(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
        if _sha(pending) != digest or _sha(source) != digest:
            raise ValueError("复制后内容校验失败，或源文件正在修改")
        if os.name == "nt":
            os.rename(pending, target)
        else:
            os.link(pending, target)
    finally:
        pending.unlink(missing_ok=True)


def _copy_tree(source, target):
    if not source.exists():
        return
    if source.resolve() != source:
        raise ValueError("旧缓存目录是链接")
    for path in sorted(source.iterdir()):
        ref = target / path.name
        if path.resolve() != path:
            raise ValueError("旧缓存含重定向路径")
        if path.is_dir():
            _copy_tree(path, ref)
        else:
            _copy_file(path, ref)


def _digest_items(items):
    evidence = []
    for item in items:
        source = Path(item["source"])
        token = None
        if source.is_file():
            stat = source.stat()
            token = [stat.st_size, stat.st_mtime_ns, stat.st_ino]
        evidence.append([item, token])
    return hashlib.sha256(json.dumps(evidence, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _legacy_home():
    explicit = os.environ.get("HORIZON_DATA_HOME")
    if explicit:
        path = Path(explicit).expanduser()
        if path.is_absolute():
            return path.resolve()
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return (Path(os.environ["LOCALAPPDATA"]) / "Horizon" / "data").resolve()
    return (Path.home() / ".local" / "share" / "Horizon" / "data").resolve()


def _legacy_appearance():
    if os.name == "nt" and os.environ.get("APPDATA"):
        base = Path(os.environ["APPDATA"])
    elif os.sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return (base / "horizon-desktop" / "appearance.json").resolve()


def _legacy_rows(db, table, field=None, values=None):
    if table not in _tables(db):
        return []
    if field is None:
        return db.execute(f"SELECT * FROM {table}").fetchall()
    return db.execute(f"SELECT * FROM {table} WHERE {field} IN (SELECT value FROM json_each(?))",
                      (json.dumps(list(values)),)).fetchall()


def _column_names(db, table):
    return [row[1] for row in db.execute(f"PRAGMA table_info({table})")]


def _write_rows(target, source, table, rows):
    if not rows:
        return
    fields = _column_names(source, table)
    metadata = target.execute(f"PRAGMA table_info({table})").fetchall()
    keys = [row[1] for row in sorted(metadata, key=lambda row: row[5]) if row[5]]
    if not keys or not set(fields) <= {row[1] for row in metadata}:
        raise ValueError(f"{table} 数据格式不兼容")
    predicate = " AND ".join(f'"{key}"=?' for key in keys)
    values = ",".join("?" for _ in fields)
    columns = ",".join(f'"{field}"' for field in fields)
    for row in rows:
        target.execute(f"INSERT OR IGNORE INTO {table}({columns}) VALUES({values})", row)
        actual = target.execute(f"SELECT {columns} FROM {table} WHERE {predicate}",
                                tuple(row[fields.index(key)] for key in keys)).fetchone()
        if actual != tuple(row):
            raise ValueError(f"{table} 已有不同的记录")


def _copy_confirmations(source, target):
    with _snapshot(source) as old:
        if not set(CONFIRMATION_TABLES) <= _tables(old):
            raise ValueError("旧版知识库与资料库审批数据库结构无效。")
        LibraryLocations.check_database(target.parent, name=target.name, missing_ok=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(target)) as new, new:
            new.execute("BEGIN IMMEDIATE")
            if new.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise ValueError("知识库与资料库审批数据库需要 SQLite 回滚日志。")
            initialize_confirmation_database(new)
            for table in CONFIRMATION_TABLES:
                _write_rows(new, old, table, _legacy_rows(old, table))


def _task_rows(db, workspace):
    if "agent_tasks" not in _tables(db):
        return []
    return db.execute("SELECT task_id,result FROM agent_tasks WHERE json_extract(result,'$.workspace')=?",
                      (workspace,)).fetchall()


def _workspace_paths(source, registry):
    paths = dict(registry.get("views", {}))
    db = source / SQLITE
    if _present(db):
        with _snapshot(db) as connection:
            if "agent_tasks" in _tables(connection):
                for path, in connection.execute("SELECT DISTINCT json_extract(result,'$.workspace') FROM agent_tasks"):
                    if isinstance(path, str) and path:
                        paths.setdefault(path, None)
    return paths


def _merge_registry(legacy, current, paths):
    views = {**paths, **current.get("views", {})}
    selected = current.get("active") or legacy.get("active")
    return {**current, "views": views, "active": selected if selected in views else "",
            "names": {**legacy.get("names", {}), **current.get("names", {})},
            "identities": {**legacy.get("identities", {}), **current.get("identities", {})}}


def _legacy_cache_path(value, workspace):
    old = workspace / ".horizon-agent"
    path = Path(value)
    if path.is_relative_to(old):
        return str(workspace / ".horizon" / "cache" / path.relative_to(old))
    return value


def _owned_rows(source, workspace, selected):
    tables = _tables(source)
    tasks = {task for task, _ in selected}
    session_ids = {data["session_id"] for _, text in selected if "session_id" in (data := json.loads(text))}
    turns = _legacy_rows(source, "agent_turns", "task_id", tasks)
    turn_ids = {row[0] for row in turns}
    children = _legacy_rows(source, "agent_children", "task_id", tasks)
    child_ids = {row[0] for row in children}
    reviews = {row[0] for row in _legacy_rows(source, "strict_delivery_candidates", "turn_id", turn_ids)}
    caches = {ref for ref, directory in _legacy_rows(source, "role_cache_owners")
              if Path(directory).is_relative_to(workspace / ".horizon-agent")}
    lookup = dict(tasks=tasks, turns=turn_ids, children=child_ids, reviews=reviews, cache=caches)
    rows = {table: _legacy_rows(source, table, field, lookup[group])
            for table, (field, group) in SESSION_FILTERS.items() if table in tables}
    entities = tasks | turn_ids | child_ids
    for table in ("agent_operations", "agent_events"):
        fields = _column_names(source, table) if table in tables else []
        for row in _legacy_rows(source, table):
            encoded = row[fields.index("result" if table == "agent_operations" else "event")]
            record = json.loads(encoded)
            if any(value in entities for value in
                   (record.get("task_id"), record.get("turn_id"), record.get("child_id"), record.get("entity_id"))):
                rows.setdefault(table, []).append(row)
    for table in ("agent_tasks", "agent_turns"):
        converted = []
        for row in rows.get(table, []):
            result = json.loads(row[-1])
            result["workspace_storage"] = True
            if table == "agent_turns" and result["status"] in ("running", "paused"):
                result["status"] = "recovery_required"
                result["version"] += 1
                result["error"] = "旧版会话已恢复。请选择是否继续执行。"
            converted.append((*row[:-1], json.dumps(result)))
        rows[table] = converted
    rows["role_cache_owners"] = [(ref, _legacy_cache_path(directory, workspace))
                                 for ref, directory in rows.get("role_cache_owners", [])]
    return rows, session_ids


def _copy_plan(source, state, session_ids):
    path = source / "agent/pi/todos.sqlite"
    if not _present(path):
        return
    dest = state / "agent/pi/todos.sqlite"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with _snapshot(path) as old, closing(sqlite3.connect(dest)) as new, new:
        new.execute("""CREATE TABLE IF NOT EXISTS plan (session TEXT PRIMARY KEY, items TEXT NOT NULL)""")
        new.execute("BEGIN IMMEDIATE")
        new.execute("CREATE TABLE IF NOT EXISTS summary (session TEXT, items TEXT NOT NULL)")
        if any(row[5] for row in new.execute("PRAGMA table_info(summary)")):
            new.execute("ALTER TABLE summary RENAME TO summary_before_upgrade")
            new.execute("CREATE TABLE summary (session TEXT, items TEXT NOT NULL)")
            new.execute("INSERT INTO summary SELECT session,items FROM summary_before_upgrade ORDER BY rowid")
            new.execute("DROP TABLE summary_before_upgrade")
        if "summary" in _tables(old):
            for session in session_ids:
                query = "SELECT items FROM summary WHERE session=? ORDER BY rowid"
                history = old.execute(query, (session,)).fetchall()
                existing = new.execute(query, (session,)).fetchall()
                common = min(len(history), len(existing))
                if history[:common] != existing[:common]:
                    raise ValueError("summary 历史顺序不一致，已保留两侧记录")
                new.executemany("INSERT INTO summary(session,items) VALUES (?,?)",
                                [(session, items) for items, in history[len(existing):]])
        new.execute("""CREATE TABLE IF NOT EXISTS receipt (session TEXT NOT NULL, call TEXT NOT NULL,
                        result TEXT NOT NULL, PRIMARY KEY(session,call))""")
        for table in ("plan", "receipt"):
            _write_rows(new, old, table, _legacy_rows(old, table, "session", session_ids))


def _copy_workspace(source, workspace, home):
    check_workspace_home(workspace, home)
    state = workspace / ".horizon"
    if state.resolve() != state:
        raise ValueError("工作区数据目录是链接")
    database = source / SQLITE
    if not _present(database):
        return
    with _snapshot(database) as old:
        tasks = _task_rows(old, str(workspace))
        if not tasks:
            return
        local_database = state / SQLITE
        if _present(local_database):
            with _snapshot(local_database) as current:
                if "storage_upgrade_workspace" in _tables(current):
                    if current.execute("SELECT 1 FROM storage_upgrade_workspace WHERE source=?", (str(source),)).fetchone():
                        return
        rows, session_ids = _owned_rows(old, workspace, tasks)
        for session in session_ids:
            stem = str(UUID(session))
            _copy_tree(source / "agent/pi/sessions" / stem, state / "agent/pi/sessions" / stem)
        for _, _, text in rows["agent_turns"]:
            digest = json.loads(text).get("attachments")
            if digest and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest):
                relative = Path("agent/attachments") / (digest + ".json")
                _copy_file(source / relative, state / relative)
        for identity, _ in tasks:
            stem = str(UUID(identity))
            _copy_tree(workspace / "tmp" / stem, state / "strict" / stem)
        _copy_tree(workspace / ".horizon-agent", state / "cache")
        _copy_plan(source, state, session_ids)

        from cache.task_cache import TaskCache
        from hostrun.agent_delivery import DeliveryService
        from hostrun.desktop_services.strict_delivery import StrictDelivery
        from hostrun.desktop_services.pedia_suggestions import _initialize as init_suggestions
        from hostrun.library_services.report_review import initialize as init_article_reviews
        agent = AgentService(state, token="storage-upgrade")
        DeliveryService(agent)
        with agent._connect() as local:
            local.execute("BEGIN IMMEDIATE")
            StrictDelivery._initialize(local)
            TaskCache.initialize(local)
            init_suggestions(local)
            init_article_reviews(local)
            local.execute("CREATE TABLE IF NOT EXISTS role_cache_pending_unlinks(ref TEXT PRIMARY KEY, media_type TEXT NOT NULL)")
            for table, records in rows.items():
                _write_rows(local, old, table, records)
            local.execute("CREATE TABLE IF NOT EXISTS storage_upgrade_workspace(source TEXT PRIMARY KEY)")
            local.execute("INSERT INTO storage_upgrade_workspace VALUES(?)", (str(source),))


class StorageUpgrade:
    def __init__(self, home, code):
        self.home = Path(home).resolve()
        self.code = Path(code).resolve()
        self.state = self.home / "storage-upgrade.json"
        self.lock = self.home / "storage-upgrade.lock"

    def _library_settings(self, source):
        return next((base / "library-locations.json" for base in (source, self.code / ".horizon")
                     if _present(base / "library-locations.json")), None)

    @staticmethod
    def _read_mapping(path):
        if path is None:
            return {}, None
        try:
            data = read_json(path, {})
            if not isinstance(data, dict):
                raise ValueError("需要 JSON 对象")
            return data, None
        except (OSError, ValueError):
            return {}, "旧版登记或设置格式无法读取。请修正源文件后重试。"

    def _legacy_archive(self, source=None):
        source = Path(source or read_json(self.state, {}).get("source") or _legacy_home())
        settings, _ = self._read_mapping(self._library_settings(source))
        archive = settings.get("archive")
        if isinstance(archive, str):
            path = Path(archive)
            if path.is_absolute():
                return path
        return None

    def offline_archive(self, source=None):
        archive = self._legacy_archive(source)
        return archive if archive is not None and not _present(archive / DATABASE) else None

    def unavailable_archive(self):
        archive = self._legacy_archive()
        if archive is not None:
            migrated = read_json(self.home / "storage-upgrade-archive.json", {})
            locations = PediaLocations(self.code, self.home)
            if migrated.get("path") == str(archive):
                registered = locations._configured().get("archive")
                return archive if registered == str(archive) and not locations.matches_archive_receipt(migrated) else None
            try:
                LibraryLocations(self.code)._read_identity(archive, "archive")
            except (OSError, ValueError, sqlite3.Error):
                return archive
        return None

    def _items(self, source):
        stored = read_json(self.state, {})
        journal = stored.get("items", {})
        checkout = self.code / ".horizon"
        workspace_config = source / "workspaces.json"
        legacy, registry_error = self._read_mapping(workspace_config)
        views = legacy.get("views", {})
        names = legacy.get("names", {})
        identities = legacy.get("identities", {})
        if (not isinstance(views, dict) or not isinstance(names, dict) or not isinstance(identities, dict)
                or any(not isinstance(value, str) for value in identities.values())
                or any(value is not None and not isinstance(value, str) for value in views.values())
                or any(not isinstance(value, str) for value in names.values())
                or not isinstance(legacy.get("active", ""), str)):
            legacy = {}
            registry_error = "旧版工作区登记结构无效。请修正源文件后重试。"
        items = []

        def add(kind, identity, original, target, *, available=True, invalid=None, **fields):
            item = {"kind": kind, "id": identity, "source": str(original), "target": str(target), **fields}
            prior = journal.get(identity, {})
            item["status"] = ("complete" if prior.get("status") == "complete" else
                              "failed" if invalid else "offline" if not available else prior.get("status", "ready"))
            if item["status"] == "failed":
                item["reason"] = invalid or prior.get("reason")
                if invalid:
                    item["invalid"] = invalid
            items.append(item)

        if source != self.home and _present(source / SQLITE):
            add("database", "application-database", source / SQLITE, self.home / SQLITE)
        confirmation_target = self.home / CONFIRMATION_DATABASE
        confirmation_sources = (
            ("checkout", checkout / CONFIRMATION_DATABASE),
            ("profile", source / CONFIRMATION_DATABASE),
        )
        seen = {confirmation_target}
        for placement, path in confirmation_sources:
            if path not in seen and (path.exists() or path.is_symlink()):
                add("confirmations", f"library-confirmations:{placement}", path, confirmation_target)
            seen.add(path)
        for relative in CONFIG_FILES:
            original = next((base / relative for base in (source, checkout) if _present(base / relative)), None)
            if original is None and relative == "electron-profile/appearance.json" and source != self.home:
                alternate = _legacy_appearance()
                if _present(alternate):
                    original = alternate
            if original is not None and original != self.home / relative:
                offline_archive = self.offline_archive(source) if relative == "library-locations.json" else None
                add("config", relative, original, self.home / relative, available=offline_archive is None)
                if offline_archive:
                    items[-1]["waiting_for"] = str(offline_archive)
        try:
            paths = _workspace_paths(source, legacy)
        except (OSError, ValueError, sqlite3.Error):
            paths = dict(legacy.get("views", {}))
        if paths or registry_error:
            add("registry", "workspace-registry", workspace_config, self.home / "workspaces.json",
                invalid=registry_error)
        for path in paths:
            workspace = Path(path)
            add("workspace", "workspace:" + path, workspace, workspace / ".horizon",
                available=workspace.is_absolute() and workspace.is_dir())
        catalog_path = source / "pedia-catalog.json"
        catalog, catalog_error = self._read_mapping(catalog_path)
        entries = catalog.get("entries", [])
        valid_entries = isinstance(entries, list) and all(
            isinstance(entry, dict) and isinstance(entry.get("path"), str)
            and Path(entry["path"]).is_absolute() and isinstance(entry.get("name"), str)
            and isinstance(entry.get("identity"), str) and len(entry["identity"]) == 32
            and all(character in "0123456789abcdef" for character in entry["identity"])
            and entry.get("visibility") == "private"
            for entry in entries
        )
        activation = catalog.get("workspaces", {})
        if (not valid_entries or not isinstance(activation, dict) or any(
            not isinstance(identities, list) or any(not isinstance(identity, str) for identity in identities)
            for identities in activation.values()
        )):
            catalog, entries = {}, []
            catalog_error = "旧版知识库登记结构无效。请修正源文件后重试。"
        catalog["entries"] = entries
        locations = PediaLocations(self.code, self.home)
        if entries or catalog_error:
            add("registry", "pedia-registry", catalog_path, self.home / "pedia-catalog.json",
                invalid=catalog_error)
            for entry in entries:
                directory = Path(entry["path"])
                add("pedia", "pedia:" + entry["identity"], directory / DATABASE,
                    locations.pedia_root / entry["identity"], available=_present(directory / DATABASE),
                    pedia_identity=entry["identity"])
        else:
            settings_path = self._library_settings(source)
            settings, _ = self._read_mapping(settings_path)
            old = settings.get("pedia")
            if isinstance(old, str) and Path(old).is_absolute():
                directory = Path(old)
                online = _present(directory / DATABASE)
                identity = None
                invalid = None
                if online:
                    try:
                        identity = LibraryLocations(self.code)._read_identity(directory, "pedia")
                    except (OSError, ValueError, sqlite3.Error):
                        invalid = "旧版知识库未通过数据库校验。"
                    else:
                        catalog = {"selected": identity, "entries": [
                            {"kind":"pedia","identity":identity,"name":directory.name,
                             "path":str(directory),"visibility":"private"}
                        ]}
                        add("registry", "pedia-registry", settings_path, self.home / "pedia-catalog.json")
                target = locations.pedia_root / identity if identity else locations.pedia_root
                add("pedia", "legacy-pedia:" + str(directory), directory / DATABASE, target,
                    available=online, invalid=invalid, pedia_identity=identity)
        if os.environ.get("HORIZON_DATA_HOME") and not source.is_dir():
            add("profile", "legacy-profile", source, self.home, available=False)
        known = {item["id"] for item in items}
        for prior in stored.get("descriptors", []):
            if prior["kind"] == "profile" and source.is_dir():
                continue
            if prior["id"] not in known:
                retained = {**prior, "status": journal.get(prior["id"], {}).get("status", "offline")}
                if retained["status"] != "complete":
                    retained["status"] = "offline"
                    retained.pop("reason", None)
                items.append(retained)
        return items, legacy, paths, catalog

    def preview(self):
        receipt = read_json(self.state, {})
        source = Path(receipt.get("source") or _legacy_home())
        items, _, _, _ = self._items(source)
        complete = bool(items) and all(item["status"] == "complete" for item in items)
        return {"source": str(source), "target": str(self.home), "items": items, "complete": complete,
                "revision": _digest_items(items), "confirmed": bool(receipt.get("confirmed"))}

    def apply(self, revision):
        with file_lock(self.lock):
            plan = self.preview()
            if revision != plan["revision"]:
                raise CommandError("upgrade_changed", "旧版数据位置已变化，请重新预览。")
            source = Path(plan["source"])
            items, legacy, paths, catalog = self._items(source)
            receipt = read_json(self.state, {})
            receipt.update(source=str(source), confirmed=True, descriptors=items)
            token = receipt.setdefault("token", uuid4().hex)
            statuses = receipt.setdefault("items", {})
            write_json(self.state, receipt)
            locations = PediaLocations(self.code, self.home)
            for item in items:
                if item["status"] in ("complete", "offline") or item["kind"] == "profile":
                    continue
                identity = item["id"]
                try:
                    if item.get("invalid"):
                        raise ValueError(item["invalid"])
                    if item["kind"] == "database":
                        old, new = Path(item["source"]), Path(item["target"])
                        with _snapshot(old) as db:
                            if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                                raise ValueError("旧应用数据库需要完成日志检查点")
                            _copy_file(old, new)
                    elif item["kind"] == "confirmations":
                        _copy_confirmations(Path(item["source"]), Path(item["target"]))
                    elif item["kind"] == "config":
                        original = Path(item["source"])
                        record = read_json(original)
                        if identity == "electron-profile/appearance.json":
                            if record not in ("system", "light", "dark"):
                                raise ValueError("旧版外观设置格式无效")
                        elif not isinstance(record, dict):
                            raise ValueError("旧版设置文件格式无效")
                        if identity == "library-locations.json" and record.get("archive"):
                            archive = Path(record["archive"])
                            opened = LibraryLocations(self.code)._read_identity(archive, "archive", full=True)
                            _copy_file(original, Path(item["target"]))
                            write_json(self.home / "storage-upgrade-archive.json", {
                                "path": str(archive), "identity": opened,
                            })
                        else:
                            _copy_file(original, Path(item["target"]))
                    elif identity == "workspace-registry":
                        path = self.home / "workspaces.json"
                        write_json(path, _merge_registry(legacy, read_json(path, {}), paths))
                    elif identity == "pedia-registry":
                        self._register_pedias(locations, catalog)
                    elif item["kind"] == "workspace":
                        workspace = Path(item["source"])
                        _copy_workspace(source, workspace, self.home)
                        if statuses.get("workspace-registry", {}).get("status") == "failed":
                            path = self.home / "workspaces.json"
                            write_json(path, _merge_registry({}, read_json(path, {}), {str(workspace): None}))
                    else:
                        self._copy_pedia(locations, item["pedia_identity"], token)
                    statuses[identity] = {"status": "complete"}
                except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
                    statuses[identity] = {"status": "failed", "reason": str(error)}
                write_json(self.state, receipt)
            write_json(self.state, receipt)
        return self.preview()

    @staticmethod
    def _register_pedias(locations, legacy):
        with locations.guard, file_lock(locations.pedia_lock):
            current = locations._catalog(writing=True)
            matched = {entry["identity"]: entry for entry in legacy["entries"]}
            matched.update((entry["identity"], entry) for entry in current["entries"])
            workspaces = {**legacy.get("workspaces", {}), **current.get("workspaces", {})}
            write_json(locations.pedia_settings, {**current, "entries": list(matched.values()),
                "selected": current.get("selected") or legacy.get("selected"), "workspaces": workspaces})

    @staticmethod
    def _copy_pedia(locations, identity, token):
        with locations.guard, file_lock(locations.pedia_lock):
            catalog = locations._catalog(writing=True)
            entry = next((item for item in catalog["entries"] if item["identity"] == identity), None)
            if entry is None:
                raise ValueError("知识库原登记尚未恢复")
            if UUID(identity).hex != identity:
                raise ValueError("知识库标识无效")
            target = locations.pedia_root
            if target.resolve() != target:
                raise ValueError("知识库目标目录是链接")
            target.mkdir(parents=True, exist_ok=True)
            with ExitStack() as locks:
                digest = locks.enter_context(_verified_snapshot(locations, Path(entry["path"]), identity))
                migrated = copy_pedia(locations, entry, target, digest, token)
                verified = locks.enter_context(_verified_snapshot(locations, Path(migrated["path"]), identity))
                if verified != digest:
                    raise ValueError("知识库复制后校验失败")
                entries = [migrated if item["identity"] == identity else item for item in catalog["entries"]]
                write_json(locations.pedia_settings, {**catalog, "entries": entries})
