"""Identify and retire positively identified, unreferenced legacy paste registrations."""
import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID


def _paste_receipt(identity, record, operations, events):
    if len(operations) != 1 or len(events) != 1 or not isinstance(record, dict):
        return False
    operation, request, initial = operations[0]
    if not isinstance(request, dict) or not isinstance(initial, dict):
        return False
    if set(request) != {"schema_version", "operation_id", "title", "text", "source_label"}:
        return False
    if request["operation_id"] != operation or request["schema_version"] != 1:
        return False
    if events[0] != {"schema_version": 1, "type": "library.material_registered",
                     "material_id": identity, "operation_id": operation}:
        return False
    if set(initial) != {"schema_version", "version", "material_id", "entity_id", "title", "source", "snapshot", "summary"}:
        return False
    current = dict(record)
    if "archived" in current and type(current["archived"]) is not bool:
        return False
    current.pop("archived", None)
    if current != initial or current["material_id"] != identity or current["entity_id"] != identity:
        return False
    try:
        if str(UUID(identity)) != identity:
            return False
    except (ValueError, TypeError):
        return False
    source, snapshot = current["source"], current["snapshot"]
    if not isinstance(source, dict) or set(source) != {"kind", "source_id", "label", "received_at"}:
        return False
    if not isinstance(snapshot, dict) or set(snapshot) != {"snapshot_id", "content_hash", "hash_algorithm", "extraction_version", "byte_length"}:
        return False
    if not isinstance(request["text"], str):
        return False
    data = request["text"].encode("utf-8")
    return (current["schema_version"] == current["version"] == 1 and current["summary"] is None
            and current["title"] == request["title"] and source["label"] == request["source_label"]
            and source["kind"] == "user_input" and snapshot["extraction_version"] == "pasted_text.v1"
            and snapshot["hash_algorithm"] == "sha256" and snapshot["byte_length"] == len(data)
            and snapshot["content_hash"] == hashlib.sha256(data).hexdigest())


def _candidates(db, tables):
    required = {"library_materials", "library_material_operations", "library_material_events"}
    if not required <= tables:
        return []
    cited_sources = set()
    for table, column, field in (("frontier_progress", "result", "source_ids"),
                                 ("library_archive_reports", "record", "covered_docs")):
        if table in tables:
            cited_sources.update(row[0] for row in db.execute(
                f"SELECT item.value FROM {table}, json_each({column}, ?) AS item", ("$." + field,)))
    result = []
    for identity, payload in db.execute("""SELECT material_id, result FROM library_materials
            WHERE json_extract(result, '$.snapshot.extraction_version') = 'pasted_text.v1' ORDER BY material_id"""):
        if identity in cited_sources:
            continue
        try:
            operations = [(op, json.loads(req), json.loads(res)) for op, req, res in db.execute(
                "SELECT operation_id, request, result FROM library_material_operations WHERE json_extract(result,'$.material_id')=?",
                (identity,))]
        except (ValueError, TypeError):
            # Some old receipts contain a tombstone string instead of the original request.
            continue
        events = [json.loads(row[0]) for row in db.execute(
            "SELECT event FROM library_material_events WHERE json_extract(event,'$.material_id')=?", (identity,))]
        record = json.loads(payload)
        if not _paste_receipt(identity, record, operations, events):
            continue
        if "library_material_references" in tables and db.execute("""SELECT 1 FROM library_material_references
                WHERE material_id=? AND (owner_id IS NOT ? OR original_hash IS NOT NULL OR content_hash IS NOT ?)""",
                (identity, "archive:" + identity + ":" + record["snapshot"]["content_hash"], record["snapshot"]["content_hash"])).fetchone():
            continue
        if "library_archive_sources" in tables:
            aliases = [json.loads(row[0]) for row in db.execute("""SELECT record FROM library_archive_sources
                WHERE source_id=? OR json_extract(record, '$.material_id')=?""", (identity, identity))]
            auto_alias = {"source_id":identity, "version":1, "title":record["title"], "label":record["source"]["label"],
                          "material_id":identity, "url":None, "status":"active"}
            if any(alias != auto_alias for alias in aliases):
                continue
        result.append(identity)
    return result


def retire_pasted(home, *, apply=False):
    database = Path(home).absolute() / "horizon.sqlite3"
    if not database.exists():
        return {"candidates": [], "removed": []}
    with closing(sqlite3.connect(database.as_uri() + ("?mode=rw" if apply else "?mode=ro"), uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE" if apply else "BEGIN")
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        candidates = _candidates(db, tables)
        if apply:
            for identity in candidates:
                if "library_archive_sources" in tables:
                    db.execute("DELETE FROM library_archive_sources WHERE source_id=?", (identity,))
                if "library_material_references" in tables:
                    db.execute("DELETE FROM library_material_references WHERE material_id=?", (identity,))
                db.execute("DELETE FROM library_material_operations WHERE json_extract(result,'$.material_id')=?", (identity,))
                db.execute("DELETE FROM library_material_events WHERE json_extract(event,'$.material_id')=?", (identity,))
                db.execute("DELETE FROM library_materials WHERE material_id=?", (identity,))
    return {"candidates": candidates, "removed": candidates if apply else []}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(retire_pasted(args.home, apply=args.apply)))
