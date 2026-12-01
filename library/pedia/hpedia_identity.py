"""Permanent identities and durable deletion markers for Hpedia entries."""
import uuid

from library.pedia.database import pedia_execute


def initialize_deleted(db):
    pedia_execute(db, "CREATE TABLE IF NOT EXISTS {pedia}.hpedia_deleted(id TEXT PRIMARY KEY, version INTEGER NOT NULL)")


def mark_deleted(db, identity, version):
    initialize_deleted(db)
    pedia_execute(db, "INSERT OR REPLACE INTO {pedia}.hpedia_deleted VALUES(?,?)", (identity, version))


def import_version(db, import_id):
    if import_id is None:
        return 1
    initialize_deleted(db)
    row = pedia_execute(db, "SELECT version FROM {pedia}.hpedia_deleted WHERE id=?", (import_id,)).fetchone()
    return row[0] + 1 if row else 1


def migrate_deleted(db):
    initialize_deleted(db)
    if not pedia_execute(db, "INSERT OR IGNORE INTO {pedia}.hpedia_migrations VALUES('deleted_ids')").rowcount:
        return
    pedia_execute(db, """INSERT OR IGNORE INTO {pedia}.hpedia_deleted
        SELECT frontier_id,json_extract(result,'$.version') FROM {pedia}.frontiers
        WHERE json_extract(result,'$.status')='deleted'""")
    pedia_execute(db, """INSERT OR IGNORE INTO {pedia}.hpedia_deleted SELECT 'q-'||body,1 FROM {pedia}.hpedia_identities
        WHERE prefix='q' AND NOT EXISTS (SELECT 1 FROM {pedia}.hpedia_questions WHERE question_id='q-'||body)""")


def allocate(db, prefix, import_id=None):
    pedia_execute(db, "CREATE TABLE IF NOT EXISTS {pedia}.hpedia_identities(body TEXT PRIMARY KEY, prefix TEXT NOT NULL)")
    if import_id is not None:
        body = import_id.removeprefix(prefix + "-")
        if len(body) != 32 or uuid.UUID(hex=body).hex != body or import_id != f"{prefix}-{body}":
            raise ValueError("invalid imported Hpedia ID")
        pedia_execute(db, "INSERT INTO {pedia}.hpedia_identities VALUES(?,?)", (body, prefix))
        return import_id
    while True:
        body = uuid.uuid4().hex
        if pedia_execute(db, "INSERT OR IGNORE INTO {pedia}.hpedia_identities VALUES(?,?)", (body, prefix)).rowcount:
            return f"{prefix}-{body}"
