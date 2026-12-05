"""Scope Librarian confirmations to the collections they can change."""

from library.locations import LibraryLocations


CONFIRMATION_DATABASE = "library-confirmations.sqlite3"
CONFIRMATION_TABLES = ("bound_requests", "bound_locks")


def initialize_confirmation_database(db, *, schema="main"):
    db.execute(f"""CREATE TABLE IF NOT EXISTS {schema}.bound_requests(
        id TEXT NOT NULL, origin TEXT NOT NULL, request TEXT NOT NULL,
        expires_at REAL NOT NULL, result TEXT NOT NULL,
        archive_id TEXT NOT NULL, pedia_id TEXT NOT NULL,
        PRIMARY KEY (id, archive_id, pedia_id))""")
    db.execute(f"""CREATE TABLE IF NOT EXISTS {schema}.bound_locks(
        term_id TEXT NOT NULL, request_id TEXT NOT NULL, pedia_id TEXT NOT NULL,
        PRIMARY KEY (term_id, pedia_id))""")


def attach_confirmations(db, locations, *, archive=False):
    path = locations.settings.parent / CONFIRMATION_DATABASE
    if path.parent.resolve() != path.parent:
        raise ValueError("linked Library settings directory")
    LibraryLocations.check_database(path.parent, name=path.name, missing_ok=True)
    db.execute("ATTACH DATABASE ? AS library_confirmations", (str(path),))
    if db.execute("PRAGMA library_confirmations.journal_mode").fetchone() != ("delete",):
        raise ValueError("Library confirmations require rollback journals")

    archive_id = (db.execute("SELECT identity FROM library_archive.library_identity").fetchone()[0]
                  if archive else "")
    pedia_id = db.execute("SELECT identity FROM library_pedia.library_identity").fetchone()[0]
    db.create_function("active_archive_identity", 0, lambda: archive_id)
    db.create_function("active_pedia_identity", 0, lambda: getattr(db, "bound_pedia_id", pedia_id))

    initialize_confirmation_database(db, schema="library_confirmations")
    db.execute("""CREATE TEMP VIEW librarian_term_requests AS
        SELECT id, origin, request, expires_at, result FROM library_confirmations.bound_requests
        WHERE archive_id IN ('', active_archive_identity())
          AND pedia_id IN ('', active_pedia_identity())""")
    db.execute("""CREATE TEMP TRIGGER write_bound_request INSTEAD OF INSERT ON librarian_term_requests BEGIN
        INSERT INTO bound_requests VALUES (NEW.id, NEW.origin, NEW.request, NEW.expires_at, NEW.result,
          CASE WHEN json_extract(NEW.result, '$.entity') IN ('source', 'report', 'progress', 'test_cleanup')
            THEN active_archive_identity() ELSE '' END,
          CASE WHEN COALESCE(json_extract(NEW.result, '$.entity'), 'term') IN
              ('term', 'question', 'frontier', 'progress', 'test_cleanup')
            THEN active_pedia_identity() ELSE '' END);
        END""")
    db.execute("""CREATE TEMP TRIGGER update_bound_request INSTEAD OF UPDATE ON librarian_term_requests BEGIN
        UPDATE bound_requests SET request=NEW.request, result=NEW.result
        WHERE id=OLD.id AND archive_id IN ('', active_archive_identity())
          AND pedia_id IN ('', active_pedia_identity());
        END""")
    db.execute("""CREATE TEMP VIEW librarian_term_locks AS
        SELECT term_id, request_id FROM library_confirmations.bound_locks WHERE pedia_id=active_pedia_identity()""")
    db.execute("""CREATE TEMP TRIGGER write_bound_lock INSTEAD OF INSERT ON librarian_term_locks BEGIN
        INSERT INTO bound_locks VALUES (NEW.term_id, NEW.request_id, active_pedia_identity());
        END""")
    db.execute("""CREATE TEMP TRIGGER delete_bound_lock INSTEAD OF DELETE ON librarian_term_locks BEGIN
        DELETE FROM bound_locks WHERE term_id=OLD.term_id AND pedia_id=active_pedia_identity();
        END""")
