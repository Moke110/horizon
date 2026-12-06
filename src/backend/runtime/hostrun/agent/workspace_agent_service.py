"""Route desktop conversations to one authoritative database per workspace."""
from pathlib import Path
from uuid import UUID
from common import read_json, write_json

from hostrun.agent_service import AgentService, CommandError
from hostrun.workspace_home import check_workspace_home


class WorkspaceAgentService:
    def __init__(self, application, workspaces):
        self.application = application
        self.home = application.home
        self._workspaces = workspaces
        self._stores = {}

    def for_workspace(self, workspace, *, create=False):
        path = Path(workspace).resolve()
        if not path.is_dir():
            raise CommandError("invalid_workspace", "工作区目录当前不可用。")
        check_workspace_home(path, self.home)
        root = path / ".horizon"
        database = root / "horizon.sqlite3"
        if database.resolve() != database:
            raise CommandError("invalid_workspace", "工作区数据目录不可重定向。")
        if not create and not database.is_file():
            return None
        if root not in self._stores:
            self._stores[root] = AgentService(root, token=self.application._token)
        return self._stores[root]

    def forget_workspace(self, workspace):
        self._stores.pop(Path(workspace).resolve() / '.horizon', None)

    def _available(self):
        workspaces = tuple(self._workspaces())
        paths = dict.fromkeys(Path(path).resolve() for path in
                              (*workspaces, *(root.parent for root in tuple(self._stores))) if path)
        for workspace in paths:
            try:
                store = self.for_workspace(workspace)
            except (OSError, CommandError):
                continue
            if store is not None:
                yield store
        yield self.application

    def locate(self, entity, identity, *, token):
        self.application._authorize(token)
        table, column = {
            "task": ("agent_tasks", "task_id"), "turn": ("agent_turns", "turn_id"),
            "child": ("agent_children", "child_id"), "delivery": ("agent_deliveries", "delivery_id"),
        }[entity]
        for store in self._available():
            with store._connect() as db:
                if entity == "delivery" and not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
                ).fetchone():
                    continue
                if db.execute(f"SELECT 1 FROM {table} WHERE {column}=?", (identity,)).fetchone():
                    return store
        raise CommandError("not_found", "工作区会话记录不可用。")

    def begin_turn(self, command, *, token):
        self.application._authorize(token)
        if not isinstance(command, dict):
            raise CommandError("invalid_command", "Invalid command schema")
        if command.get("task_id"):
            store = self.locate("task", command["task_id"], token=token)
        elif command.get("workspace") and command.get("draft") is True:
            store = self.for_workspace(command["workspace"], create=True)
            command = {**command, "workspace_storage": True}
        else:
            store = self.application
        return store.begin_turn(command, token=token)

    def list_tasks(self, *, token):
        self.application._authorize(token)
        tasks = {}
        for store in self._available():
            for task in store.list_tasks(token=token):
                tasks.setdefault(task["task_id"], task)
        return list(tasks.values())

    def list_turns(self, task_id=None, *, token):
        self.application._authorize(token)
        if task_id:
            return self.locate("task", task_id, token=token).list_turns(task_id, token=token)
        turns = {}
        for store in self._available():
            for turn in store.list_turns(token=token):
                turns.setdefault(turn["turn_id"], turn)
        return list(turns.values())

    def recoverable_turns(self, *, token):
        self.application._authorize(token)
        migrated = read_json(self.home / "storage-upgrade.json", {}).get("confirmed")
        return [turn for turn in self.list_turns(token=token) if turn["status"] == "running"
                and (not turn.get("workspace") or
                     (Path(turn["workspace"]).is_dir() and (turn.get("workspace_storage") or not migrated)))]

    def list_schedules(self, *, token):
        return self.application.list_schedules(token=token)

    def schedule_command(self, command, *, token):
        return self.application.schedule_command(command, token=token)

    def read_task(self, task_id, *, token):
        return self.locate("task", task_id, token=token).read_task(task_id, token=token)

    def read_turn(self, turn_id, *, token):
        return self.locate("turn", turn_id, token=token).read_turn(turn_id, token=token)

    def set_archived(self, task_id, workspace, archived, *, stop=False, token):
        return self.locate("task", task_id, token=token).set_archived(
            task_id, workspace, archived, stop=stop, token=token
        )

    def set_precision(self, task_id, precision, *, token):
        return self.locate("task", task_id, token=token).set_precision(task_id, precision, token=token)

    def append_message(self, command, *, token):
        return self.locate("task", command.get("task_id"), token=token).append_message(command, token=token)

    def append_trace(self, turn_id, event, *, parent=None, token):
        return self.locate("turn", turn_id, token=token).append_trace(turn_id, event, parent=parent, token=token)

    def list_trace(self, task_id, *, token):
        return self.locate("task", task_id, token=token).list_trace(task_id, token=token)

    def list_children(self, task_id, *, token):
        return self.locate("task", task_id, token=token).list_children(task_id, token=token)

    def start_child(self, command, *, token):
        return self.locate("task", command.get("task_id"), token=token).start_child(command, token=token)

    def attempt_child(self, command, *, token):
        return self.locate("child", command.get("child_id"), token=token).attempt_child(command, token=token)

    def finish_child(self, command, *, token):
        return self.locate("child", command.get("child_id"), token=token).finish_child(command, token=token)

    def question_round(self, task_id, *, token):
        return self.locate("task", task_id, token=token).question_round(task_id, token=token)

    def change_questions(self, task_id, action, fields, *, token):
        return self.locate("task", task_id, token=token).change_questions(task_id, action, fields, token=token)

    def commit_turn(self, command, *, token):
        return self.locate("turn", command.get("turn_id"), token=token).commit_turn(command, token=token)

    def transition_turn(self, command, *, token):
        return self.locate("turn", command.get("turn_id"), token=token).transition_turn(command, token=token)

    def attempt_turn(self, command, *, token):
        return self.locate("turn", command.get("turn_id"), token=token).attempt_turn(command, token=token)

    def while_turn_running(self, turn_id, expected_version, *, token):
        return self.locate("turn", turn_id, token=token).while_turn_running(turn_id, expected_version, token=token)

    def turn_home(self, turn_id, *, token):
        return self.locate("turn", turn_id, token=token).home


    def draft(self, workspace, task_id, *, token, value=None):
        self.application._authorize(token)
        if workspace not in self._workspaces():
            raise CommandError("invalid_workspace", "请先打开要编辑的工作区。")
        if task_id:
            task = self.read_task(task_id, token=token)
            if task.get("workspace") != workspace:
                raise CommandError("wrong_workspace", "会话属于其他工作区。")
            key = str(UUID(task_id))
        else:
            key = "new"
        store = self.for_workspace(workspace, create=value is not None)
        if store is None:
            return {"text": "", "files": []}
        path = store.home / "drafts" / (key + ".json")
        if path.resolve() != path:
            raise CommandError("invalid_workspace", "草稿目录不可重定向。")
        if value is None:
            from hostrun.desktop_services.workspace_identity import inspect_workspace, relocate_path
            state = inspect_workspace(workspace)
            alias = state.get("draft_aliases", {}).get(key)
            if not path.exists() and alias:
                fallback = path.with_name(str(UUID(alias)) + ".json")
                if fallback.resolve() == fallback:
                    path = fallback
            draft = read_json(path, {"text": "", "files": []})
            text = draft["text"]
            for identity in (*state.get("reference_aliases", []),):
                text = text.replace(f"#horizon-local/{identity}/", f"#horizon-local/{state['id']}/")
            files = [{**file, "path": relocate_path(file.get("path"), state.get("origins", []), workspace)}
                     for file in draft["files"]]
            return {**draft, "text": text, "files": files}
        if value["text"] or value["files"]:
            write_json(path, value)
        else:
            from hostrun.desktop_services.workspace_identity import inspect_workspace
            if inspect_workspace(workspace).get("draft_aliases", {}).get(key):
                write_json(path, value)
            else:
                path.unlink(missing_ok=True)
        return value
