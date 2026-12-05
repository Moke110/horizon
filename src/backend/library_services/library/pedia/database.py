"""Pedia SQL and connection boundary."""

from contextlib import contextmanager
import sqlite3

from hostrun.agent_service import CommandError
from hostrun.managed_database import database_connection
from library.locations import DATABASE, LibraryConnection
from library.confirmations import attach_confirmations


def pedia_execute(db, sql, parameters=()):
    return db.execute(sql.replace("{pedia}", getattr(db, "pedia_schema", "main")), parameters)


def pedia_executemany(db, sql, parameters):
    return db.executemany(sql.replace("{pedia}", getattr(db, "pedia_schema", "main")), parameters)


def attach_pedia(db, locations, schema="library_pedia"):
    path = locations.path("pedia")
    try:
        locations.check_database(path)
        db.execute("ATTACH DATABASE ? AS ?", ((path / DATABASE).as_uri() + "?mode=rw", schema))
    except (OSError, ValueError, sqlite3.Error) as error:
        raise CommandError("invalid_library_location", "无法访问百科数据库") from error
    if db.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
        raise CommandError("invalid_library_location", "图书馆事务需要 SQLite 回滚日志")


def attach_archive(db, locations):
    path = locations.path("archive")
    try:
        locations.check_database(path)
        mode = "ro" if getattr(locations, "archive_unavailable", None) else "rw"
        db.execute("ATTACH DATABASE ? AS library_archive", ((path / DATABASE).as_uri() + "?mode=" + mode,))
    except (OSError, ValueError, sqlite3.Error) as error:
        raise CommandError("invalid_library_location", "无法访问资料库数据库") from error
    if db.execute("PRAGMA library_archive.journal_mode").fetchone() != ("delete",):
        raise CommandError("invalid_library_location", "图书馆事务需要 SQLite 回滚日志")


@contextmanager
def pedia_connection(home, locations, *, archive=False):
    if locations is None:
        with database_connection(home) as db:
            yield db
        return
    with locations.guard, database_connection(home, factory=LibraryConnection) as db:
        if archive:
            attach_archive(db, locations)
        attach_pedia(db, locations)
        if db.execute("PRAGMA main.journal_mode").fetchone() != ("delete",):
            raise CommandError("invalid_library_location", "图书馆事务需要 SQLite 回滚日志")
        attach_confirmations(db, locations, archive=archive)
        yield db


def initialize_pedia(db):
    from library.pedia import frontier_progress, hpedia, hpedia_identity, hpedia_migration, hpedia_transfer
    from library.pedia.frontier import FrontierService
    from library.pedia.knowledge_cards import KnowledgeCardService

    KnowledgeCardService.initialize_entries(db)
    FrontierService.initialize_database(db)
    hpedia.initialize_database(db)
    frontier_progress.initialize(db)
    hpedia_migration.migrate(db)
    hpedia_identity.migrate_deleted(db)
    hpedia_transfer.initialize(db)
