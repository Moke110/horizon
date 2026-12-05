"""Library storage boundary for the Librarian."""

from contextlib import contextmanager
from functools import cached_property
from copy import copy

from hostrun.managed_database import database_connection
from library.locations import DATABASE, LibraryConnection, connected_archive_references
from library.confirmations import attach_confirmations

from library.archive.archive_reports import ArchiveReports, REPORT_ID
from library.archive.archive_sources import ArchiveSources

from library.pedia import frontier_progress
from library.pedia.database import attach_pedia
from hostrun import convergence
from library.pedia import hpedia
from library.pedia.frontier import FrontierService
from hostrun.library_tags import visible_tags
from hostrun.agent_service import CommandError


class Library:
    def __init__(self, cards, *, token, frontiers, clock, locations=None):
        self._cards = copy(cards) if cards.locations is not locations else cards
        self._cards.locations = locations
        self.locations = locations
        if locations is not None and not (locations.path("pedia") / DATABASE).is_file():
            locations.current("pedia")
        self.authorize(token)
        self._frontiers = frontiers if frontiers is not None else FrontierService(cards.home, token=token, clock=clock, locations=locations)

    @cached_property
    def archive(self):
        return ArchiveSources(self.connect, self._cards.materials, self.locations)

    @cached_property
    def reports(self):
        return ArchiveReports(self.connect, self.archive)

    @property
    def home(self):
        return self._cards.home

    def authorize(self, token):
        self._cards._authorize(token)

    @contextmanager
    def connect(self):
        if self.locations is None:
            with self._cards._connect() as db:
                yield db
            return
        with self.locations.guard, database_connection(self._cards.home, factory=LibraryConnection) as db, db:
            # Persistent main + rollback journals preserve cross-file commits.
            archive = self.locations.path("archive")
            try:
                self.locations.check_database(archive)
                mode = "ro" if getattr(self.locations, "archive_unavailable", None) else "rw"
                db.execute("ATTACH DATABASE ? AS library_archive", ((archive / DATABASE).as_uri() + "?mode=" + mode,))
            except (OSError, ValueError) as error:
                raise CommandError("invalid_library_location", "无法访问资料库数据库") from error
            for schema in ("main", "library_archive"):
                if db.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                    raise CommandError("invalid_library_location", "图书馆事务需要 SQLite 回滚日志")
            attach_pedia(db, self.locations)
            attach_confirmations(db, self.locations, archive=True)
            yield db

    def list(self, *, token):
        return self._cards.list(token=token)

    def query(self, *, token, **filters):
        return self._cards.query(token=token, **filters)

    def view(self, term_id, *, token):
        return self._cards.view(term_id, token=token)

    @property
    def history_metadata(self):
        return self._cards.HISTORY

    def history_removed(self, db):
        return self._cards.history_removed(db)

    def history_project(self, term, removed):
        return self._cards.history_project(term, removed)

    def check_write_lock(self, db, term_id, *, now=None):
        self._cards._check_term_lock(db, term_id, now)

    def read_in_transaction(self, db, term_id):
        return self._cards.read_in_transaction(db, term_id)

    def query_all_in_transaction(self, db):
        return self._cards.query_all_in_transaction(db)

    def term_fields(self, command):
        return self._cards._fields(command)

    def term_relations(self, db, term_id, relations):
        return self._cards._relations(db, term_id, relations)

    def apply(self, db, action, command, *, token, now=None, origin="manual",
              import_id=None, preserve_historical_content=False):
        return self._cards.apply_in_transaction(
            db, "delete_entry" if action == "delete" else action, command, token=token, lock_clock=now,
            origin=origin, import_id=import_id, preserve_historical_content=preserve_historical_content)

    def list_frontiers(self, *, token):
        return self._frontiers.list(token=token)

    def view_frontier(self, frontier_id, *, token):
        return self._frontiers.view(frontier_id, token=token)

    @staticmethod
    def read_frontier_in_transaction(db, frontier_id):
        return FrontierService.read_in_transaction(db, frontier_id)

    @staticmethod
    def query_frontiers_in_transaction(db):
        return FrontierService.query_all_in_transaction(db)

    def list_progress(self, frontier_id, *, token):
        self.authorize(token)
        with self.connect() as db:
            self._frontiers.read_in_transaction(db, frontier_id)
            frontier_progress.initialize(db)
            progress = frontier_progress.list_for_frontier(db, frontier_id)
            if self.locations is not None:
                for item in progress:
                    connected = set(connected_archive_references(db, item))
                    detached = [identity for identity in item["source_ids"] if identity not in connected]
                    if detached:
                        item["disconnected_source_ids"] = detached
            return progress

    def check_frontier_lock(self, db, frontier_id, *, now=None):
        self._frontiers.check_write_lock(db, frontier_id, now=now)

    def apply_frontier(self, db, action, command, *, token, now, origin="manual",
                       import_id=None, preserve_historical_content=False):
        command = {"schema_version": 1, **command}
        return self._frontiers.apply_in_transaction(
            db, action, command, token=token, lock_clock=now, origin=origin,
            import_id=import_id, preserve_historical_content=preserve_historical_content)

    def apply_progress(self, db, action, command, *, now, import_id=None):
        frontier = self._frontiers.read_in_transaction(db, command.get("frontier_id"))
        self._frontiers.check_write_lock(db, frontier["frontier_id"], now=now)
        return frontier_progress.apply(
            db, action, command, frontier=frontier, now=now, import_id=import_id,
            check_reference=lambda identity, retained: self._check_progress_reference(db, identity, retained),
            archive_identity=self._archive_identity(db) if self.locations is not None else None,
        )

    @staticmethod
    def _archive_identity(db):
        return db.execute("SELECT identity FROM library_archive.library_identity").fetchone()[0]

    def _check_progress_reference(self, db, identity, retained):
        if REPORT_ID.fullmatch(identity):
            try:
                self.reports.read_in_transaction(db, identity)
            except CommandError as error:
                if error.code != "report_deleted" or not retained:
                    raise
        else:
            self.archive.read_in_transaction(db, identity)
        self.archive.check_write_lock(db, identity)

    def notify_frontier(self, frontier):
        self._frontiers.notify_committed(frontier)

    @staticmethod
    def initialize_questions(db):
        hpedia.initialize_database(db)

    def bulletin_links(self, *, token):
        self.authorize(token)
        with self.connect() as db:
            db.execute("BEGIN")
            terms = self.query_all_in_transaction(db)
            questions = hpedia.list_questions(db)
            frontiers = self.query_frontiers_in_transaction(db)
        return [
            {"kind": kind, "id": row[id_field], "title": row[title_field],
             "convergence": convergence.current(row), "validity": row["validity"], "tracked": True,
             "summary": row["content"] if kind == "term" else row["answer"],
             "term_ids": ([row[id_field], *row.get("relations", [])] if kind == "term"
                          else row.get("term_ids", [])), **visible_tags(row)}
            for kind, records, id_field, title_field in (
                ("term", terms, "card_id", "title"),
                ("question", questions, "question_id", "prompt"))
            for row in records
            if row.get("status", "active") == "active" and row["tracked"]
        ] + [
            {"kind": "frontier", "id": row["frontier_id"], "title": row["question"],
             "summary": row["description"], "term_ids": hpedia.referenced_terms(row["question"], row["description"]),
             "tracked": True, **visible_tags(row)}
            for row in frontiers if row["status"] != "deleted" and row["tracked"]
        ]

    def list_questions(self, *, token):
        self.authorize(token)
        with self.connect() as db:
            return hpedia.list_questions(db)

    def view_question(self, question_id, *, token):
        self.authorize(token)
        with self.connect() as db:
            return hpedia.read(db, question_id)

    def apply_question(self, db, action, command, *, now, import_id=None, preserve_historical_content=False):
        def check_question_lock(question_id):
            locked = db.execute("""SELECT 1 FROM librarian_term_locks AS lock
                JOIN librarian_term_requests AS request ON request.id=lock.request_id
                WHERE lock.term_id=? AND request.expires_at>?""",
                                ("question:" + question_id, now)).fetchone()
            if locked:
                raise CommandError("question_locked", "百科问题正在等待确认")

        return hpedia.apply(db, action, command, read_term=lambda term_id: self.read_in_transaction(db, term_id),
                            check_question_lock=check_question_lock, now=now, import_id=import_id,
                            preserve_historical_content=preserve_historical_content)

    def notify_committed(self, term):
        self._cards.notify_committed(term)
