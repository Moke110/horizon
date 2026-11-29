"""Seed past-version SQLite fixtures for compatibility and migration tests."""
import hashlib
import json
import uuid
from datetime import datetime, timezone


def seed_pasted(materials, command, *, token):
    """Reproduce the persisted shapes from the retired paste writer."""
    materials._authorize(token)
    data = command["text"].encode()
    digest = hashlib.sha256(data).hexdigest()
    materials._publish(data, digest)
    identity = str(uuid.uuid4())
    source = dict(source_id=str(uuid.uuid4()), kind="user_input", label=command["source_label"],
                  received_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    snapshot = dict(snapshot_id=str(uuid.uuid4()), content_hash=digest, hash_algorithm="sha256",
                    extraction_version="pasted_text.v1", byte_length=len(data))
    record = dict(schema_version=1, material_id=identity, entity_id=identity, version=1,
                  title=command["title"], source=source, snapshot=snapshot, summary=None)
    payload = json.dumps(record, ensure_ascii=False)
    operation = command["operation_id"]
    event = dict(schema_version=1, type="library.material_registered", material_id=identity, operation_id=operation)
    with materials._connect() as db:
        db.execute("INSERT INTO library_materials VALUES(?,?)", (identity, payload))
        db.execute("INSERT INTO library_material_operations VALUES(?,?,?)", (operation, json.dumps(command), payload))
        db.execute("INSERT INTO library_material_events(event) VALUES(?)", (json.dumps(event),))
    return record


def seed_removed(materials, identity):
    with materials._connect() as db:
        db.execute("INSERT INTO library_removed_materials VALUES(?,?)", (identity, "historical"))
        db.execute("DELETE FROM library_materials WHERE material_id=?", (identity,))


def bound_references(materials, identity):
    with materials._connect() as db:
        return [{"owner_id": row[0]} for row in db.execute(
            "SELECT owner_id FROM library_material_references WHERE material_id=?", (identity,))]


def seed_source(librarian, *, title, label, url=None, material_id=None, tags=None):
    row = dict(source_id=str(uuid.uuid4()), version=1, title=title, label=label, url=url,
               material_id=material_id, status="active")
    if tags:
        row["tags"] = tags
    with librarian.library.connect() as db:
        librarian.library.archive.initialize(db)
        db.execute("INSERT INTO library_archive_sources VALUES(?,?)", (row["source_id"], json.dumps(row)))
    return row


def seed_offline_document(librarian, fields):
    row = dict(source_id=fields["source_id"], version=1, sha256=fields["sha256"], file_path=None,
               title=fields["title"], summary=fields["summary"], label=fields["summary"], citation=fields.get("citation"),
               status="active", media_type=fields.get("media_type"), material_id=None, url=None)
    with librarian.library.connect() as db:
        librarian.library.archive.initialize(db)
        db.execute("INSERT INTO library_archive_sources VALUES(?,?)", (row["source_id"], json.dumps(row)))
    return row
