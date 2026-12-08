"""Read a selected collection snapshot and import independent entries."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

from hostrun.agent_service import CommandError
from library.pedia.database import pedia_execute
from library.pedia.hpedia_identity import allocate
from library.pedia.hpedia import referenced_terms

TABLES = {"term": ("knowledge_cards", "card_id", "title"),
          "question": ("hpedia_questions", "question_id", "prompt"),
          "frontier": ("frontiers", "frontier_id", "question")}
LINK = re.compile(r"\[\[term:(t-[0-9a-f]{32})\]\]")


def entries(db):
    result = {}
    for kind, (table, field, title) in TABLES.items():
        for identity, encoded in pedia_execute(db, f"SELECT {field},result FROM {{pedia}}.{table}"):
            data = json.loads(encoded)
            if data.get("status") == "deleted":
                continue
            if (data[field] != identity or not isinstance(data[title], str)
                    or not re.fullmatch(kind[0] + "-[0-9a-f]{32}", identity)):
                raise ValueError("invalid entry")
            result[identity] = {"kind": kind, "data": data}
            fields = {"term": ("content",), "question": ("answer",), "frontier": ("description",)}
            if any(not isinstance(data.get(key), str) for key in fields[kind]):
                raise ValueError("invalid entry content")
            for key in ("aliases", "relations", "term_ids"):
                if key in data and (not isinstance(data[key], list)
                                    or any(not isinstance(ref, str) for ref in data[key])):
                    raise ValueError("invalid entry references")
    return result


def names(entry):
    data = entry["data"]
    title = data[TABLES[entry["kind"]][2]]
    return {name.strip().lower() for name in [title, *data.get("aliases", [])] if name.strip()}


def remap(data, mapping):
    data = data.copy()
    for field in ("relations", "term_ids"):
        if field in data:
            data[field] = list(dict.fromkeys(mapping[ref] for ref in data[field] if ref in mapping))
    for field in ("content", "prompt", "answer", "description", "question"):
        if isinstance(data.get(field), str):
            data[field] = LINK.sub(lambda m: "[[term:" + mapping[m[1]] + "]]" if m[1] in mapping else "", data[field])
    return data


def write_entry(db, kind, identity, data):
    table, field, _ = TABLES[kind]
    data = {**data, field: identity}
    pedia_execute(db, f"INSERT INTO {{pedia}}.{table} ({field},result) VALUES(?,?)",
                  (identity, json.dumps(data, ensure_ascii=False)))
    if kind == "question":
        for ref in dict.fromkeys([*data.get("term_ids", []), *referenced_terms(data["prompt"], data["answer"])]):
            pedia_execute(db, "INSERT INTO {pedia}.hpedia_term_references VALUES(?,?)", (identity, ref))


def begin_merge(db, path):
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as source:
            source.execute("PRAGMA trusted_schema=OFF")
            source.execute("BEGIN")
            tables = {name for name, in source.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
            required = {"library_identity", "hpedia_identities", *(table for table, _, _ in TABLES.values())}
            if not required <= tables or source.execute("SELECT kind FROM library_identity").fetchall() != [("pedia",)]:
                raise ValueError("invalid collection")
            incoming = entries(source)
            incoming_names = {key: names(entry) for key, entry in incoming.items()}
    except (sqlite3.Error, ValueError, TypeError, KeyError, AttributeError, OSError) as error:
        raise CommandError("invalid_pedia", "请选择有效的 Horizon 知识库 SQLite 文件。") from error
    local = entries(db)
    targets = {}
    for key, entry in local.items():
        for name in names(entry):
            targets.setdefault(name, set()).add(key)
    occupied = {body for body, in pedia_execute(db, "SELECT body FROM {pedia}.hpedia_identities")}
    occupied.update(key[2:] for key in local)
    mapping = {}
    conflicts = []
    for key, group in incoming_names.items():
        matches = sorted(set().union(*(targets.get(name, set()) for name in group)))
        if matches:
            conflicts.extend({"source": key, "target": match} for match in matches)
        else:
            mapping[key] = allocate(db, key[0], None if key[2:] in occupied else key)
            occupied.add(mapping[key][2:])
    for key, identity in mapping.items():
        entry = incoming[key]
        write_entry(db, entry["kind"], identity, remap(entry["data"], mapping))
    return {"conflicts": conflicts, "mapping": mapping, "incoming": incoming}
