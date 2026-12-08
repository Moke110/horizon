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

BODY = {"term": "content", "question": "answer", "frontier": "description"}


def unique(values):
    return list(dict.fromkeys(values))


def pair_entries(db, session):
    pair = session["conflicts"][0]
    local = entries(db)
    previous = session["mapping"].get(pair["source"])
    return {"target": local[pair["target"]],
            "source": local[previous] if previous else session["incoming"][pair["source"]]}


def preview(pair, choices):
    if choices not in (["source"], ["target"], ["target", "source"], ["source", "target"]):
        raise ValueError("请选择原卡")
    first = pair[choices[0]]
    kind = first["kind"]
    data = first["data"].copy()
    if len(choices) == 2:
        other = pair[choices[1]]
        if other["kind"] != kind:
            raise ValueError("异类型只能选择一张卡片")
        title = TABLES[kind][2]
        seen = {data[title].strip().lower()}
        aliases = []
        for alias in [*data.get("aliases", []), other["data"][title], *other["data"].get("aliases", [])]:
            if alias.strip() and alias.strip().lower() not in seen:
                aliases.append(alias)
                seen.add(alias.strip().lower())
        data["aliases"] = aliases
        for field,value in other["data"].items():
            if field == "aliases":
                continue
            if isinstance(value, list):
                data[field] = [*data.get(field, []), *(v for v in value if v not in data.get(field, []))]
            elif field not in data:
                data[field] = value
        body = BODY[kind]
        paragraphs = [p.strip() for side in ("target", "source")
                      for p in re.split(r"\n\s*\n", pair[side]["data"][body]) if p.strip()]
        data[body] = "\n\n".join(unique(paragraphs))
    return kind, data


def remove_entry(db, kind, key):
    table, field, _ = TABLES[kind]
    if kind == "question":
        pedia_execute(db, "DELETE FROM {pedia}.hpedia_term_references WHERE question_id=?", (key,))
    pedia_execute(db, f"DELETE FROM {{pedia}}.{table} WHERE {field}=?", (key,))


def confirm_pair(db, session, choices, edits):
    pair = session["conflicts"][0]
    cards = pair_entries(db, session)
    kind, data = preview(cards, choices)
    title, body = TABLES[kind][2], BODY[kind]
    for field in (title, body, "aliases"):
        if field in edits:
            value = edits[field]
            if field == "aliases":
                if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                    raise ValueError("别名无效")
            elif not isinstance(value, str) or not value.strip():
                raise ValueError("标题和正文不能为空")
            data[field] = value
    local = entries(db)
    identity = allocate(db, kind[0])
    replaced = {pair["target"]}
    previous = session["mapping"].get(pair["source"])
    if previous:
        replaced.add(previous)
    redirects = {key: identity if key in replaced else key for key in local}
    mapping = {key: redirects.get(value,value) for key,value in session["mapping"].items()}
    mapping[pair["source"]] = identity
    # Translate each side in its original namespace before joining outgoing edges.
    sides = {side: remap(card["data"], mapping if side == "source" and not previous else redirects)
             for side, card in cards.items()}
    # Apply the appropriate namespace to selected text, including edited inline links.
    translated = {side: {"kind": cards[side]["kind"], "data": values} for side, values in sides.items()}
    _, translated_data = preview(translated, choices)
    primary_names = mapping if choices[0] == "source" and not previous else redirects
    for field in (title, body):
        if field in edits:
            data[field] = remap({field:data[field]}, {**redirects, **mapping, **primary_names})[field]
        else:
            data[field] = translated_data[field]
    for field in ("relations", "term_ids"):
        if any(field in side for side in sides.values()):
            data[field] = unique(ref for side in sides.values() for ref in side.get(field, []))
    for key in replaced:
        remove_entry(db, local[key]["kind"], key)
    for key, entry in local.items():
        if key in replaced:
            continue
        updated = remap(entry["data"], redirects)
        # References to a queued source were omitted at import until this confirmation.
        for source, destination in session["mapping"].items():
            if destination != key:
                continue
            snapshot = session["incoming"][source]["data"]
            for field in ("relations", "term_ids"):
                if pair["source"] in snapshot.get(field, []):
                    updated[field] = unique([*updated.get(field, []), identity])
            if source not in session.get("resolved", set()):
                for field,value in remap(snapshot, mapping).items():
                    if isinstance(value, str) and LINK.search(str(snapshot.get(field,""))):
                        updated[field] = value
        if updated != entry["data"]:
            remove_entry(db, entry["kind"], key)
            write_entry(db, entry["kind"], key, updated)
    write_entry(db, kind, identity, data)
    conflicts = [{**p,"target":redirects.get(p["target"],p["target"])} for p in session["conflicts"][1:]]
    return {**session, "mapping":mapping, "conflicts":conflicts,
            "resolved":session.get("resolved", set()) | {pair["source"]},
            "confirmed":session.get("confirmed",0)+1}


def merge_view(db, session):
    result = {"remaining":len(session["conflicts"]), "confirmed":session.get("confirmed",0)}
    if session["conflicts"]:
        pair = pair_entries(db,session)
        result["pair"] = pair
        choices = [["source"],["target"]]
        if pair["source"]["kind"] == pair["target"]["kind"]:
            choices += [["source","target"],["target","source"]]
        result["previews"] = {",".join(choice):preview(pair,choice)[1] for choice in choices}
    return result
