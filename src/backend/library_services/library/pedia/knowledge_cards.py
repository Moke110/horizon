"""Local Knowledge Cards (知识卡片), independent of Feishu.

A Knowledge Card is the Explorer's manually maintained unit of concept, method
or knowledge point. It lives in the stable data home (the same
``horizon.sqlite3`` as Frontier and AgentService). K2 supports manual
creation, editing and archiving with an ``expected_version`` guard.

Known state is not inferred from reading, retrieval or ratings. Only a card
created or updated through this authenticated service is known while active.

``query`` is the read-only public seam for read-only consumers: it returns
full committed cards with their versions so a caller can pin what it read.
"""

from __future__ import annotations
from library.pedia.database import pedia_connection, pedia_execute

import json
import time
from library.pedia.hpedia_identity import allocate, import_version, mark_deleted
from contextlib import contextmanager
from pathlib import Path

from hostrun.agent_service import CommandError
from hostrun.library_tags import new_test_tags, visible_tags
from hostrun.convergence import attributes, compatibility_state, current as current_convergence, validate as validate_convergence
from hostrun.knowledge_history import set_path, validate_reason
from library.archive.library_materials import MaterialsService

# Bounded budgets keep a card editable in the desktop form and printable in a
# list without turning the knowledge base into a document store.
_TITLE_BYTES = 500
_CONTENT_BYTES = 20000
_ALIAS_BYTES = 256
_CARD_ID_BYTES = 128
_MAX_ALIASES = 32
_MAX_RELATIONS = 32
_MAX_QUERY_IDS = 100

_RETIRED_FIELDS = {"sources", "provenance", "source_pending", "source_removed"}


def _bounded_text(value, *, name, byte_limit, required=True):
    if not isinstance(value, str) or len(value.encode("utf-8")) > byte_limit:
        raise CommandError("invalid_card", f"{name} exceeds its bound")
    if required and not value.strip():
        raise CommandError("invalid_card", f"{name} must not be empty")
    return value


def _bounded_strings(value, *, name, byte_limit, max_items):
    if value is None:
        value = []
    if not isinstance(value, list) or len(value) > max_items:
        raise CommandError("invalid_card", f"{name} must be a bounded list")
    cleaned = []
    for item in value:
        if not isinstance(item, str) or not item.strip() \
                or len(item.encode("utf-8")) > byte_limit:
            raise CommandError("invalid_card",
                               f"{name} items must be bounded nonempty strings")
        cleaned.append(item)
    return list(dict.fromkeys(cleaned))


def _validate_questionable(value):
    if not isinstance(value, bool):
        raise CommandError("invalid_card", "questionable must be true or false")
    return value


def without_retired_term_fields(card):
    return {field: value for field, value in card.items() if field not in _RETIRED_FIELDS}


def _read_snapshot(encoded):
    return _project_card(json.loads(encoded))


def _project_card(card):
    card = without_retired_term_fields(card)
    card.pop("recall_terms", None)
    card.update(attributes(card))
    return card


class KnowledgeCardService:
    """Authenticated public CRUD for local Knowledge Cards."""

    # Metadata the cross-owner history helper reads. Every mutable field is an
    # atomic inverse-patch unit; only an ordinary update is undoable.
    HISTORY = {
        "kind": "card",
        "table": "knowledge_cards",
        "operations": "knowledge_card_operations",
        "events": "knowledge_card_events",
        "id_field": "card_id",
        "event_type": "knowledge_card.undo",
        "editable": (("title",), ("content",), ("aliases",),
                     ("relations",),
                     ("questionable",), ("convergence",), ("validity",), ("tracked",), ("certainty",)),
        "defaults": {("convergence",): current_convergence,
                     ("validity",): lambda record: attributes(record)["validity"],
                     ("tracked",): lambda record: attributes(record)["tracked"],
                     ("certainty",): lambda record: attributes(record)["certainty"]},
    }

    def __init__(self, home, *, token, clock=time.time, on_change=None, locations=None, materials=None):
        if not isinstance(token, str) or not token:
            raise ValueError("A launch token is required")
        self.home = Path(home)
        self.locations = locations
        if locations is not None:
            locations.current("pedia")
        self._token = token
        self.materials = materials if materials is not None else MaterialsService(home, token=token)
        self.clock = clock
        self.on_change = on_change or (lambda event: None)
        with self._connect() as db:
            self.initialize_database(db)

    @staticmethod
    def initialize_entries(db):
        # Keep executescript() out of the transaction path: Frontier may
        # resolve knowledge inside their own BEGIN IMMEDIATE.
        db.execute("CREATE TABLE IF NOT EXISTS knowledge_cards(card_id TEXT PRIMARY KEY,result TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS knowledge_card_operations(operation_id TEXT PRIMARY KEY,request TEXT NOT NULL,result TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS knowledge_card_events(sequence INTEGER PRIMARY KEY AUTOINCREMENT,operation_id TEXT UNIQUE NOT NULL,event TEXT NOT NULL)")

    @staticmethod
    def initialize_database(db):
        KnowledgeCardService.initialize_entries(db)
        db.execute("""CREATE TABLE IF NOT EXISTS main.librarian_term_requests(
            id TEXT PRIMARY KEY, origin TEXT NOT NULL, request TEXT NOT NULL,
            expires_at REAL NOT NULL, result TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS main.librarian_term_locks(
            term_id TEXT PRIMARY KEY, request_id TEXT NOT NULL)""")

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
        row = pedia_execute(db, "SELECT request,result FROM {pedia}.knowledge_card_operations WHERE operation_id=?",
                         (command["operation_id"],)).fetchone()
        if row:
            stored = json.loads(row[0])
            stored["command"] = without_retired_term_fields(stored["command"])
            if json.dumps(stored, sort_keys=True) != encoded:
                raise CommandError("operation_conflict", "operation_id conflicts")
            return encoded, _read_snapshot(row[1])
        return encoded, None

    def _notify(self, card):
        try:
            self.on_change({"schema_version": 1, "card_id": card["card_id"],
                            "version": card["version"], "status": card["status"]})
        except Exception:
            pass  # A disconnected viewer cannot undo committed work.

    def notify_committed(self, card):
        """Notify after a trusted caller's group transaction has committed."""
        self._notify(card)

    @staticmethod
    def _event_json(event, origin):
        return json.dumps(event)

    def history_removed(self, db):
        return None

    def history_project(self, card, removed):
        """Project only fields still in the term model."""
        return _project_card(card)

    @staticmethod
    def history_undoable(record):
        return record.get("status") == "active"

    def _check_term_lock(self, db, term_id, lock_clock=None):
        now = self.clock() if lock_clock is None else lock_clock
        locked = db.execute("""SELECT 1 FROM librarian_term_locks AS lock
            JOIN librarian_term_requests AS request ON request.id=lock.request_id
            WHERE lock.term_id=? AND request.expires_at>?""",
                            (term_id, now)).fetchone()
        if locked:
            raise CommandError("term_locked", "术语正在等待确认")

    def apply_history_undo(self, db, record, fields):
        """Apply trusted historical editable fields."""
        self._check_term_lock(db, record["card_id"])
        updated = json.loads(json.dumps(record))
        for path, value in fields.items():
            set_path(updated, path, value)
        updated.update(attributes(updated))
        if ("relations",) in fields:
            self._relations(db, record["card_id"], updated["relations"])
        updated["known"] = True
        return updated

    @staticmethod
    def _fields(command):
        fields = {}
        if "title" in command:
            fields["title"] = _bounded_text(command["title"], name="title",
                                            byte_limit=_TITLE_BYTES)
        if "content" in command:
            fields["content"] = _bounded_text(command["content"], name="content",
                                              byte_limit=_CONTENT_BYTES)
        if "aliases" in command:
            fields["aliases"] = _bounded_strings(command["aliases"], name="aliases",
                                                byte_limit=_ALIAS_BYTES, max_items=_MAX_ALIASES)
        if "relations" in command:
            fields["relations"] = _bounded_strings(command["relations"], name="relations",
                                                   byte_limit=_CARD_ID_BYTES,
                                                   max_items=_MAX_RELATIONS)
        if "questionable" in command:
            fields["questionable"] = _validate_questionable(command["questionable"])
        if "convergence" in command:
            fields["convergence"] = validate_convergence(command["convergence"])
            fields["questionable"] = fields["convergence"] != "resolved"
        return fields

    def _relations(self, db, card_id, relations):
        for relation in relations:
            if relation == card_id:
                raise CommandError("invalid_card", "知识卡片不能关联自身")
            self._read(db, relation)
        return relations

    def create(self, command, *, token):
        self._authorize(token)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            card, changed = self.apply_in_transaction(
                db, "create", command, token=token)
        if changed:
            self.notify_committed(card)
        return card

    def apply_in_transaction(self, db, action, command, *, token, origin="manual", lock_clock=None, import_id=None):
        """Apply one Knowledge Card write on the caller's open transaction.

        The caller owns BEGIN, COMMIT and notification.
        """
        self._authorize(token)
        self._validate_command(command)
        command = without_retired_term_fields(command)
        validate_reason(command.get("reason"), code="invalid_card")
        if origin != "manual":
            raise ValueError("Unknown Knowledge Card origin")
        if action not in ("create", "update", "delete_entry"):
            raise CommandError("invalid_command", "Unknown Knowledge Card action")
        encoded, previous = self._replay(db, command, action, origin)
        if previous is not None:
            return previous, False
        if action == "create":
            card_id = allocate(db, "t", import_id)
            now = int(self.clock())
            fields = self._fields(command)
            if "title" not in fields or "content" not in fields:
                raise CommandError("invalid_card", "title and content are required")
            card = {
                "schema_version": 1,
                "operation_id": command["operation_id"],
                "card_id": card_id,
                "version": import_version(db, import_id),
                "title": fields["title"],
                "content": fields["content"],
                "aliases": fields.get("aliases", []),
                "relations": self._relations(db, card_id, fields.get("relations", [])),
                "questionable": fields.get("questionable", False),
                "known": True,
                "origin": "manual",
                "status": "active",
                **new_test_tags(command),
                "created_at": now,
                "updated_at": now,
            }
            card.update(attributes({}, command))
            if "validity" in command or "tracked" in command:
                card["questionable"] = card["validity"] == "questionable"
                fields["convergence"] = compatibility_state(card)
            if "convergence" in fields:
                card["convergence"] = fields["convergence"]
            pedia_execute(db, "INSERT INTO {pedia}.knowledge_cards VALUES(?,?)",
                       (card_id, json.dumps(card)))
            pedia_execute(db, "INSERT INTO {pedia}.knowledge_card_operations VALUES(?,?,?)",
                       (command["operation_id"], encoded, json.dumps(card)))
            pedia_execute(db, "INSERT INTO {pedia}.knowledge_card_events(operation_id,event) VALUES(?,?)",
                       (command["operation_id"], self._event_json({
                           "schema_version": 1, "type": "knowledge_card.created",
                           "card_id": card_id, "operation_id": command["operation_id"]}, origin)))
            return card, True
        card = self._read(db, command.get("card_id"))
        self._check_term_lock(db, card["card_id"], lock_clock)
        if action == "update":
            fields = self._fields(command)
            if "questionable" in fields and "convergence" not in fields and "convergence" in card:
                fields["convergence"] = (
                    "resolved" if not fields["questionable"] else
                    "unresolved" if card["convergence"] == "resolved" else card["convergence"])
            if any(key in command for key in ("validity", "tracked", "certainty")):
                fields.update(attributes(card, command))
            if type(command.get("expected_version")) is not int \
                    or command["expected_version"] != card["version"]:
                self._conflict(command, card, fields)
            if card["status"] == "archived" and import_id != card["card_id"]:
                raise CommandError("invalid_transition", "已归档的知识卡片不能编辑")
            if "status" in command:
                raise CommandError("invalid_status", "请用归档操作改变知识卡片状态")
            if "relations" in fields:
                self._relations(db, card["card_id"], fields["relations"])
            updated = dict(card)
            updated["operation_id"] = command["operation_id"]
            updated.update(fields)
            updated.update(attributes(card, command))
            if "validity" in command or "tracked" in command:
                updated["questionable"] = updated["validity"] == "questionable"
                updated["convergence"] = compatibility_state(updated)
            updated["status"] = "active"
            updated["known"] = True
            event_type = "knowledge_card.updated"
        else:
            if type(command.get("expected_version")) is not int \
                    or command["expected_version"] != card["version"]:
                self._conflict(command, card, {})
            updated = dict(card, operation_id=command["operation_id"], status="deleted", known=False)
            mark_deleted(db, card["card_id"], card["version"] + 1)
            event_type = "knowledge_card.deleted"
        updated["version"] = card["version"] + 1
        updated["updated_at"] = int(self.clock())
        if action == "delete_entry":
            pedia_execute(db, "DELETE FROM {pedia}.knowledge_cards WHERE card_id=?", (card["card_id"],))
        else:
            pedia_execute(db, "UPDATE {pedia}.knowledge_cards SET result=? WHERE card_id=?", (json.dumps(updated), card["card_id"]))
        pedia_execute(db, "INSERT INTO {pedia}.knowledge_card_operations VALUES(?,?,?)",
                   (command["operation_id"], encoded, json.dumps(updated)))
        pedia_execute(db, "INSERT INTO {pedia}.knowledge_card_events(operation_id,event) VALUES(?,?)",
                   (command["operation_id"], self._event_json({
                       "schema_version": 1, "type": event_type,
                       "card_id": card["card_id"],
                       "operation_id": command["operation_id"],
                       "version": updated["version"]}, origin)))
        return updated, True

    @classmethod
    def query_all_in_transaction(cls, db):
        """Read every committed card, newest row first, on the caller's transaction."""
        rows = pedia_execute(db, "SELECT result FROM {pedia}.knowledge_cards ORDER BY rowid DESC").fetchall()
        return [_read_snapshot(row[0]) for row in rows]

    def list(self, *, token):
        """List all committed cards, including archived ones with their status."""
        self._authorize(token)
        with self._connect() as db:
            db.execute("BEGIN")
            cards = self.query_all_in_transaction(db)
        return [self._summary(card) for card in cards]

    def query(self, *, token, card_ids=None, include_archived=False):
        """Read committed cards for read-only consumers, carrying versions.

        ``card_ids`` pins an exact set of cards (unknown ids raise ``not_found``);
        omitting it returns every committed card. Archived cards are mixed in
        only when ``include_archived`` is explicitly true.
        """
        self._authorize(token)
        if type(include_archived) is not bool:
            raise CommandError("invalid_query", "include_archived must be true or false")
        if card_ids is None:
            identifiers = None
        else:
            identifiers = _bounded_strings(card_ids, name="card_ids",
                                           byte_limit=_CARD_ID_BYTES,
                                           max_items=_MAX_QUERY_IDS)
            if not identifiers:
                raise CommandError("invalid_query", "card_ids must not be empty")
        with self._connect() as db:
            db.execute("BEGIN")
            if identifiers is None:
                cards = self.query_all_in_transaction(db)
            else:
                cards = [self._read(db, card_id) for card_id in identifiers]
        return [card for card in cards
                if include_archived or (card["status"] == "active" and card["known"])]

    @staticmethod
    def _summary(card):
        return {
            "card_id": card["card_id"],
            "version": card["version"],
            "title": card["title"],
            "content": card["content"],
            "aliases": card.get("aliases", []),
            "status": card["status"],
            "questionable": card["questionable"],
            **attributes(card),
            **({"convergence": card["convergence"]} if "convergence" in card else {}),
            **visible_tags(card),
            "updated_at": card["updated_at"],
        }

    def view(self, card_id, *, token):
        self._authorize(token)
        with self._connect() as db:
            db.execute("BEGIN")
            return self._read(db, card_id)

    @staticmethod
    def _read(db, card_id):
        if not isinstance(card_id, str) or not card_id.strip():
            raise CommandError("not_found", "Unknown Knowledge Card")
        row = pedia_execute(db, "SELECT result FROM {pedia}.knowledge_cards WHERE card_id=?",
                         (card_id,)).fetchone()
        if not row:
            raise CommandError("not_found", "Unknown Knowledge Card")
        return _read_snapshot(row[0])

    @classmethod
    def read_in_transaction(cls, db, card_id):
        """Read owned data on an authenticated caller's open transaction."""
        return cls._read(db, card_id)

    def _conflict(self, command, card, fields):
        submitted = {}
        changed = []
        for name in ("title", "content", "aliases",
                     "relations", "questionable", "convergence", "validity", "tracked", "certainty"):
            if name not in fields:
                continue
            submitted[name] = fields[name]
            current_value = current_convergence(card) if name == "convergence" else card[name]
            if fields[name] != current_value:
                changed.append(name)
        error = CommandError("version_conflict", "知识卡片已被修改，请查看差异后重试")
        error.details = {
            "expected_version": command.get("expected_version"),
            "current_version": card["version"],
            "current": dict(card),
            "submitted": submitted,
            "changed": changed,
        }
        raise error

    def update(self, command, *, token):
        self._authorize(token)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            card, changed = self.apply_in_transaction(
                db, "update", command, token=token)
        if changed:
            self.notify_committed(card)
        return card
