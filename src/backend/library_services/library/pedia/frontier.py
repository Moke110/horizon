"""Persist Pedia Frontiers, tracking choices and resolution history."""

from __future__ import annotations
from library.pedia.database import pedia_connection, pedia_execute

import json
import time
from library.pedia.hpedia_identity import allocate, import_version, mark_deleted
from contextlib import contextmanager
from pathlib import Path

from library.pedia.hpedia import referenced_terms
from library.pedia.writing import validate_frontier
from hostrun.agent_service import CommandError
from hostrun.library_tags import new_test_tags, visible_tags
from hostrun.knowledge_history import set_path, validate_reason

FRONTIER_STATUSES = ("following", "paused", "resolved", "deleted")
ACTIVE_STATUS = "following"

_QUESTION_BYTES = 1000


def _validate_question(question):
    if not isinstance(question, str) or not question.strip() or len(question.encode("utf-8")) > _QUESTION_BYTES:
        raise CommandError("invalid_scope", "A bounded Frontier question is required")
    return question


def frontier_description(record):
    """Carry text from older Frontiers forward as notes, without executing it."""
    if "description" in record:
        value = record["description"]
        if not isinstance(value, str) or len(value.encode("utf-8")) > 65536:
            raise CommandError("invalid_command", "Invalid Frontier description")
        return value
    historical = record.get("scope", {})
    constraints = record.get("hard_constraints", {})
    if not isinstance(historical, dict) or not isinstance(constraints, dict):
        raise CommandError("invalid_command", "Invalid historical Frontier")
    text = historical.get("text", "")
    if not isinstance(text, str):
        raise CommandError("invalid_command", "Invalid historical Frontier text")
    parts = [text] if text else []
    for group, key in ((historical, "alternatives"), (constraints, "must_include"),
                       (constraints, "exclude"), (historical, "sources")):
        values = group.get(key, [])
        if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
            raise CommandError("invalid_command", "Invalid historical Frontier notes")
        parts.extend(values)
    return "\n".join(parts)


def _validate_status(status):
    if status not in FRONTIER_STATUSES[:-1]:
        raise CommandError("invalid_status", "请选择关注中、已暂停或已解决")
    return status


def _tracking_status(command, fallback):
    if "tracked" not in command:
        return _validate_status(command.get("status", fallback))
    if type(command["tracked"]) is not bool or "status" in command:
        raise CommandError("invalid_status", "请单独指定追踪选择或前沿状态")
    if command["tracked"]:
        return ACTIVE_STATUS
    return "resolved" if fallback == "resolved" else "paused"


def _project(frontier):
    frontier["description"] = frontier_description(frontier)
    frontier.pop("scope", None)
    frontier.pop("hard_constraints", None)
    frontier["tracked"] = frontier["status"] == ACTIVE_STATUS
    if frontier["status"] == "resolved":
        frontier["was_resolved"] = True
    return frontier


def _validate_relations(relations):
    if relations != []:
        raise CommandError("invalid_scope", "此版本的 Frontier 关联须为空列表")
    return []


class FrontierService:
    """Authenticated public CRUD for local Frontiers in the stable data home."""

    HISTORY = {
        "kind": "frontier",
        "location": "pedia",
        "table": "frontiers",
        "operations": "frontier_operations",
        "events": "frontier_events",
        "id_field": "frontier_id",
        "event_type": "frontier.undo",
        "editable": (("question",), ("description",), ("status",), ("relations",)),
    }

    def __init__(self, home, *, token, clock=time.time, on_change=None, locations=None):
        if not isinstance(token, str) or not token:
            raise ValueError("A launch token is required")
        self.home = Path(home)
        self.locations = locations
        if locations is not None:
            locations.current("pedia")
        self._token = token
        self.clock = clock
        self.on_change = on_change or (lambda event: None)
        with self._connect() as db:
            self.initialize_database(db)

    @staticmethod
    def initialize_database(db):
        # Execute statements one at a time: executescript() implicitly commits
        # the caller's transaction, which would break Frontier atomicity
        # when resolution runs inside a BEGIN IMMEDIATE.
        db.execute("CREATE TABLE IF NOT EXISTS frontiers(frontier_id TEXT PRIMARY KEY,result TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS frontier_operations(operation_id TEXT PRIMARY KEY,request TEXT NOT NULL,result TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS frontier_events(sequence INTEGER PRIMARY KEY AUTOINCREMENT,operation_id TEXT UNIQUE NOT NULL,event TEXT NOT NULL)")

    @contextmanager
    def _connect(self):
        with pedia_connection(self.home, self.locations) as db:
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def _authorize(self, token):
        import hmac

        if not isinstance(token, str) or not hmac.compare_digest(token, self._token):
            raise PermissionError("Unauthorized desktop command")

    @staticmethod
    def _validate_command(command):
        if not isinstance(command, dict) or type(command.get("schema_version")) is not int \
                or command["schema_version"] != 1 \
                or not isinstance(command.get("operation_id"), str) or not command["operation_id"].strip():
            raise CommandError("invalid_command", "schema_version and operation_id required")

    @staticmethod
    def _replay(db, command, action, origin="manual"):
        request = {"action": action, "command": command}
        encoded = json.dumps(request, sort_keys=True)
        row = pedia_execute(db, "SELECT request,result FROM {pedia}.frontier_operations WHERE operation_id=?",
                         (command["operation_id"],)).fetchone()
        if row:
            if row[0] != encoded:
                raise CommandError("operation_conflict", "operation_id conflicts")
            return encoded, _project(json.loads(row[1]))
        return encoded, None

    def _notify(self, frontier):
        try:
            self.on_change({"schema_version": 1, "frontier_id": frontier["frontier_id"],
                            "version": frontier["version"], "status": frontier["status"]})
        except Exception:
            pass  # A disconnected viewer cannot undo committed work.

    def notify_committed(self, frontier):
        """Notify after a trusted caller's group transaction has committed."""
        self._notify(frontier)

    @staticmethod
    def _event_json(event, origin):
        return json.dumps(event)

    @staticmethod
    def history_removed(db):
        """A Frontier has no material citations to project as removed."""
        return set()

    @staticmethod
    def history_project(frontier, removed):
        return _project(frontier)

    @staticmethod
    def history_undoable(record):
        return record.get("status") in ("following", "paused", "resolved")

    def check_write_lock(self, db, frontier_id, *, now=None):
        if not db.execute("""
            SELECT 1 FROM sqlite_temp_master WHERE name='librarian_term_locks'
            UNION ALL
            SELECT 1 FROM sqlite_master WHERE name='librarian_term_locks'
        """).fetchone():
            return
        if db.execute("""SELECT 1 FROM librarian_term_locks AS lock
            JOIN librarian_term_requests AS request ON request.id = lock.request_id
            WHERE lock.term_id=? AND request.expires_at>?""",
                      ("frontier:" + frontier_id, self.clock() if now is None else now)).fetchone():
            raise CommandError("frontier_locked", "前沿正在等待确认")

    def apply_history_undo(self, db, record, fields):
        """Restore historical leaves and validate their updated Frontier record."""
        self.check_write_lock(db, record["frontier_id"])
        updated = json.loads(json.dumps(record))
        for path, value in fields.items():
            set_path(updated, path, value)
        updated["description"] = frontier_description(updated)
        return _project(updated)

    def create(self, command, *, token):
        self._authorize(token)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            frontier, changed = self.apply_in_transaction(
                db, "create", command, token=token)
        if changed:
            self.notify_committed(frontier)
        return frontier

    def apply_in_transaction(self, db, action, command, *, token, origin="manual", lock_clock=None,
                             import_id=None, preserve_historical_content=False):
        """Apply one Frontier write on the caller's open transaction.

        The caller owns BEGIN, COMMIT and notification. Replays return their
        original record and ``changed=False`` so a group commit does not notify
        twice.
        """
        self._authorize(token)
        self._validate_command(command)
        validate_reason(command.get("reason"), code="invalid_scope")
        if origin != "manual":
            raise ValueError("Unknown Frontier origin")
        if action not in ("create", "update", "delete"):
            raise CommandError("invalid_command", "Unknown Frontier action")
        encoded, previous = self._replay(db, command, action, origin)
        if previous is not None:
            return previous, False
        if action == "create":
            frontier_id = allocate(db, "f", import_id)
            now = int(self.clock())
            frontier = {
                "schema_version": 1,
                "operation_id": command["operation_id"],
                "frontier_id": frontier_id,
                "version": import_version(db, import_id),
                "question": _validate_question(command.get("question")),
                "status": _tracking_status(command, ACTIVE_STATUS),
                "description": frontier_description(command),
                "relations": _validate_relations(command.get("relations", [])),
                **new_test_tags(command),
                "created_at": now,
                "updated_at": now,
            }
            if not preserve_historical_content:
                validate_frontier({"description": frontier["description"]})
            if frontier["status"] == "resolved":
                frontier["resolved_at"] = now
            _project(frontier)
            pedia_execute(db, "INSERT INTO {pedia}.frontiers VALUES(?,?)", (frontier_id, json.dumps(frontier)))
            pedia_execute(db, "INSERT INTO {pedia}.frontier_operations VALUES(?,?,?)",
                       (command["operation_id"], encoded, json.dumps(frontier)))
            pedia_execute(db, "INSERT INTO {pedia}.frontier_events(operation_id,event) VALUES(?,?)",
                       (command["operation_id"], self._event_json(
                           {"schema_version": 1, "type": "frontier.created",
                            "frontier_id": frontier_id,
                            "operation_id": command["operation_id"]}, origin)))
            return frontier, True
        frontier_id = command.get("frontier_id")
        frontier = self._read(db, frontier_id)
        self.check_write_lock(db, frontier_id, now=lock_clock)
        if type(command.get("expected_version")) is not int or command["expected_version"] != frontier["version"]:
            raise CommandError("version_conflict", "Frontier 已被修改，请刷新后重试")
        if frontier["status"] == "deleted":
            raise CommandError("invalid_transition",
                               "已删除的 Frontier 不能编辑" if action == "update"
                               else "该 Frontier 已删除")
        updated = dict(frontier)
        updated["operation_id"] = command["operation_id"]
        if action == "update":
            if "question" in command:
                updated["question"] = _validate_question(command["question"])
            if "description" in command:
                updated["description"] = frontier_description(command)
                if not preserve_historical_content:
                    validate_frontier({"description": updated["description"]}, frontier)
            if "status" in command or "tracked" in command:
                updated["status"] = _tracking_status(command, frontier["status"])
            if "relations" in command:
                if command["relations"] != frontier.get("relations", []):
                    updated["relations"] = _validate_relations(command["relations"])
            event_type = "frontier.updated"
        else:
            updated["status"] = "deleted"
            mark_deleted(db, frontier_id, frontier["version"] + 1)
            event_type = "frontier.deleted"
        updated["version"] = frontier["version"] + 1
        updated["updated_at"] = int(self.clock())
        if updated["status"] == "resolved" and frontier["status"] != "resolved":
            updated["resolved_at"] = updated["updated_at"]
        _project(updated)
        pedia_execute(db, "UPDATE {pedia}.frontiers SET result=? WHERE frontier_id=?",
                   (json.dumps(updated), frontier_id))
        pedia_execute(db, "INSERT INTO {pedia}.frontier_operations VALUES(?,?,?)",
                   (command["operation_id"], encoded, json.dumps(updated)))
        pedia_execute(db, "INSERT INTO {pedia}.frontier_events(operation_id,event) VALUES(?,?)",
                   (command["operation_id"], self._event_json(
                       {"schema_version": 1, "type": event_type,
                        "frontier_id": frontier_id,
                        "operation_id": command["operation_id"],
                        "version": updated["version"]}, origin)))
        return updated, True

    @classmethod
    def query_all_in_transaction(cls, db):
        """Read every committed Frontier, newest row first, on the caller's transaction."""
        rows = pedia_execute(db, "SELECT result FROM {pedia}.frontiers ORDER BY rowid DESC").fetchall()
        return [_project(json.loads(row[0])) for row in rows]

    def list(self, *, token):
        self._authorize(token)
        with self._connect() as db:
            frontiers = self.query_all_in_transaction(db)
        return [self._summary(frontier) for frontier in frontiers]

    @staticmethod
    def _summary(frontier):
        return {"frontier_id": frontier["frontier_id"], "version": frontier["version"],
                "question": frontier["question"], "status": frontier["status"],
                "tracked": frontier["tracked"],
                "description": frontier["description"][:256],
                "term_ids": referenced_terms(frontier["question"], frontier["description"]), "updated_at": frontier["updated_at"],
                **visible_tags(frontier)}

    def view(self, frontier_id, *, token):
        self._authorize(token)
        with self._connect() as db:
            return self._read(db, frontier_id)

    @staticmethod
    def _read(db, frontier_id):
        if not isinstance(frontier_id, str) or not frontier_id.strip():
            raise CommandError("not_found", "Unknown Frontier")
        row = pedia_execute(db, "SELECT result FROM {pedia}.frontiers WHERE frontier_id=?", (frontier_id,)).fetchone()
        if not row:
            raise CommandError("not_found", "Unknown Frontier")
        return _project(json.loads(row[0]))

    @classmethod
    def read_in_transaction(cls, db, frontier_id):
        """Read one committed Frontier on the caller's open transaction."""
        return cls._read(db, frontier_id)

    def update(self, command, *, token):
        self._authorize(token)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            frontier, changed = self.apply_in_transaction(
                db, "update", command, token=token)
        if changed:
            self.notify_committed(frontier)
        return frontier

    def delete(self, command, *, token):
        """Delete a Frontier by marking it terminal; history and materials stay."""
        self._authorize(token)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            frontier, changed = self.apply_in_transaction(
                db, "delete", command, token=token)
        if changed:
            self.notify_committed(frontier)
        return frontier
