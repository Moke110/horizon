"""Workspace identity and transactional relocation of its own durable records."""
from contextlib import closing
import hashlib
import json
import ntpath
from pathlib import Path, PurePosixPath, PureWindowsPath
import sqlite3
from uuid import UUID, uuid4, uuid5

from hostrun.agent_service import CommandError
from hostrun.workspace_home import check_workspace_home


RECORDS = {
    "agent_tasks": ("task_id", "result"),
    "agent_turns": ("turn_id", "task_id", "result"),
    "agent_trace": ("turn_id", "event"),
    "agent_children": ("child_id", "task_id", "result"),
    "agent_operations": ("operation_id", "request", "result"),
    "agent_events": ("operation_id", "event"),
    "agent_deliveries": ("delivery_id", "task_id", "result"),
    "strict_delivery_candidates": ("child_id", "turn_id", "destination", "findings"),
    "strict_delivery_audits": ("child_id", "context", "result"),
    "strict_delivery_rebuilds": ("child_id", "previous_id"),
    "strict_delivery_update_decisions": ("child_id",),
    "strict_delivery_review_basis": ("child_id",),
    "strict_delivery_suggestion_decisions": ("candidate_id",),
    "role_cache_owners": ("directory",),
}
IDS = {
    "agent_tasks": "task_id", "agent_turns": "turn_id", "agent_children": "child_id",
    "agent_deliveries": "delivery_id",
}
JSON_COLUMNS = {"result", "event", "request", "findings", "context"}
PROSE_FIELDS = {"text", "title", "content", "error", "answer", "summary", "prompt", "result"}
UNSET = object()


def _tables(db):
    return {name for name, in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}


def _read(db, tables):
    if "workspace_identity" in tables:
        row = db.execute("SELECT state FROM workspace_identity WHERE singleton=1").fetchone()
        if row:
            return json.loads(row[0])
    if "agent_tasks" in tables:
        paths = {task["workspace"] for encoded, in db.execute("SELECT result FROM agent_tasks")
                 if (task := json.loads(encoded)).get("workspace")}
        if len(paths) == 1:
            return {"path": paths.pop()}
    return {}


def inspect_workspace(workspace):
    workspace = Path(workspace)
    database = workspace / ".horizon" / "horizon.sqlite3"
    if not database.is_file() or database.resolve() != database:
        return {}
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        return _read(db, _tables(db))


def _write(db, data):
    db.execute("CREATE TABLE IF NOT EXISTS workspace_identity (singleton INTEGER PRIMARY KEY CHECK(singleton=1), state TEXT NOT NULL)")
    db.execute("INSERT INTO workspace_identity VALUES (1,?) ON CONFLICT(singleton) DO UPDATE SET state=excluded.state",
               (json.dumps(data, ensure_ascii=False),))


def update_workspace(store, *, name=None, pedias=None, selected=UNSET):
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        data = _read(db, _tables(db))
        if not data.get("id"):
            return
        if name is not None:
            data["name"] = name
        if pedias is not None:
            data["pedias"] = [{"identity": item["identity"], "name": item["name"]} for item in pedias]
        if selected is not UNSET:
            data["selected"] = selected
        _write(db, data)


def _path_type(value):
    return PureWindowsPath if PureWindowsPath(value).drive else PurePosixPath


def _legacy_key(value):
    value = ntpath.normcase(value) if _path_type(value) is PureWindowsPath else value
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def relocate_path(value, origins, target):
    if not isinstance(value, str) or not value:
        return value
    for origin in origins:
        path_type = _path_type(origin)
        try:
            relative = path_type(value).relative_to(path_type(origin))
        except ValueError:
            continue
        if ".." not in relative.parts:
            return str(Path(target).joinpath(*relative.parts))
    return value


def _rekey(db, tables, new_id):
    namespace = UUID(new_id)
    return {
        value: str(uuid5(namespace, value))
        for table, column in IDS.items() if table in tables
        for value, in db.execute(f"SELECT {column} FROM {table}")
    }


def _rewrite_records(db, tables, origin, target, data, new_id, *, fork, interrupt):
    ids = _rekey(db, tables, new_id) if fork else {}
    task_ids = [task_id for task_id, in db.execute("SELECT task_id FROM agent_tasks")] if fork else []
    keys = {data.get("id"), _legacy_key(origin)}
    if origin != target:
        keys.add(_legacy_key(target))
    target_key = new_id

    def update(value, field=None):
        if isinstance(value, str):
            for key in keys - {None}:
                value = value.replace(f"#horizon-local/{key}/", f"#horizon-local/{target_key}/")
            if field in PROSE_FIELDS:
                return value
            return relocate_path(ids.get(value, value), [origin], target)
        if isinstance(value, list):
            return [update(item) for item in value]
        if isinstance(value, dict):
            return {ids.get(key, key): update(item, key) for key, item in value.items()}
        return value

    for table, columns in RECORDS.items():
        if table not in tables:
            continue
        for rowid, *values in db.execute(f"SELECT rowid,{','.join(columns)} FROM {table}").fetchall():
            rewritten = []
            for column, value in zip(columns, values):
                if value is not None and column in JSON_COLUMNS:
                    original = json.loads(value)
                    result = update(original)
                    if fork and table in ("agent_tasks", "agent_turns") and result.get("task_id"):
                        result["storage_task_id"] = original.get("storage_task_id", original["task_id"])
                    if interrupt and table == "agent_turns" and result["status"] in ("running", "paused", "recovery_required"):
                        result["workspace_transfer"] = True
                        if result["status"] in ("running", "paused"):
                            result.update(status="recovery_required", version=result["version"] + 1,
                                          error="此会话的执行已中断。请选择是否继续。")
                    value = json.dumps(result, ensure_ascii=False) if result != original else value
                else:
                    value = update(value)
                rewritten.append(value)
            if rewritten != values:
                assignments = ",".join(f"{column}=?" for column in columns)
                db.execute(f"UPDATE {table} SET {assignments} WHERE rowid=?", (*rewritten, rowid))
    if fork:
        old_drafts = data.get("draft_aliases", {})
        draft_dir = Path(target) / ".horizon" / "drafts"
        aliases = {}
        for task_id in task_ids:
            owned_file = draft_dir / (str(UUID(task_id)) + ".json")
            aliases[ids[task_id]] = task_id if owned_file.is_file() else old_drafts.get(task_id, task_id)
        data["draft_aliases"] = aliases
    data["selected"] = ids.get(data.get("selected"), data.get("selected"))


def open_workspace(service, registry, directory, *, token, decision=None, name=None, pedias=None):
    service.application._authorize(token)
    if not isinstance(directory, (str, Path)) or not directory:
        raise CommandError("invalid_workspace", "请选择工作区目录。")
    if decision not in (None, "switch", "fork"):
        raise CommandError("invalid_workspace", "请选择如何打开工作区。")
    try:
        workspace = Path(directory).resolve(strict=True)
        check_workspace_home(workspace, service.home)
        if not workspace.is_dir() or (workspace / ".horizon").resolve() != workspace / ".horizon":
            raise CommandError("invalid_workspace", "请选择有效的工作区目录。")
        data = inspect_workspace(workspace)
    except (OSError, RuntimeError, sqlite3.Error) as error:
        raise CommandError("invalid_workspace", "无法读取所选工作区。") from error

    path = str(workspace)
    views = dict(registry.get("views", {}))
    names = dict(registry.get("names", {}))
    identities = dict(registry.get("identities", {}))
    existing_id = data.get("id")
    if existing_id is not None:
        try:
            UUID(existing_id)
        except (TypeError, ValueError, AttributeError) as error:
            raise CommandError("invalid_workspace", "工作区标识无法读取。") from error
    origin = data.get("path", path)
    prior = next((key for key, identity in identities.items() if identity == existing_id and key != path), None)
    if prior is None and not existing_id and origin != path and origin in views:
        prior = origin
    if prior is None and existing_id and origin != path and Path(origin).is_dir():
        if inspect_workspace(Path(origin)).get("id") == existing_id:
            prior = origin
    if prior and Path(prior).is_dir() and decision is None:
        error = CommandError("workspace_copy", "原工作区与副本同时存在，请选择位置或独立打开。")
        error.details = {"original": prior, "copy": path}
        raise error

    fork = bool(prior and Path(prior).is_dir() and decision == "fork")
    identity = uuid4().hex if fork else (existing_id or identities.get(path) or uuid4().hex)
    known = path in views or prior in views
    selected = views.get(prior) if prior and not fork else views.get(path)
    if selected:
        data["selected"] = selected

    store = service.for_workspace(path, create=True)
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        tables = _tables(db)
        if fork or origin != path or not existing_id or not known:
            _rewrite_records(db, tables, origin, path, data, identity,
                             fork=fork, interrupt=fork or origin != path or not known)
        if origin != path:
            data["origins"] = list(dict.fromkeys([*data.get("origins", []), origin]))
        data["reference_aliases"] = sorted(set(data.get("reference_aliases", [])) |
                                           ({existing_id} if existing_id else set()) |
                                           {_legacy_key(origin), _legacy_key(path)})
        data["reference_aliases"] = [key for key in data["reference_aliases"] if key != identity]
        registered_name = name or names.get(prior or path)
        if registered_name:
            data["name"] = registered_name
        data.update(id=identity, path=path)
        if pedias is not None:
            data["pedias"] = [{"identity": item["identity"], "name": item["name"]} for item in pedias]
        _write(db, data)

    if prior and not fork:
        views.pop(prior, None)
        names.pop(prior, None)
        identities.pop(prior, None)
        service.forget_workspace(prior)
    views[path] = data.get("selected")
    if data.get("name"):
        names[path] = data["name"]
    identities[path] = identity
    return {**registry, "active": path, "views": views, "names": names, "identities": identities}
