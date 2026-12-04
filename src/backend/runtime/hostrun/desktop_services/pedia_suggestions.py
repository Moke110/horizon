"""Offer optional Pedia additions after delivering the reviewed candidate."""
import hashlib
import json
import unicodedata

from hostrun.agent_service import CommandError


def _term_key(name):
    return unicodedata.normalize("NFKC", name).strip().casefold()


def _initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS strict_delivery_suggestion_decisions(
        candidate_id TEXT NOT NULL, term_key TEXT NOT NULL, decision TEXT NOT NULL,
        PRIMARY KEY(candidate_id, term_key))""")


def _cards(db, library, turn_ids, *, scoped=False):
    if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='strict_delivery_audits'").fetchone():
        return []
    _initialize(db)
    rows = db.execute("""SELECT c.turn_id, c.child_id, c.digest, c.destination, a.context, a.result
        FROM strict_delivery_candidates AS c JOIN strict_delivery_audits AS a USING(child_id)
        WHERE c.turn_id IN (SELECT value FROM json_each(?))
          AND c.status IN ('approved', 'released')
          AND json_array_length(a.result, '$.omissions') > 0
          AND NOT EXISTS (SELECT 1 FROM strict_delivery_candidates AS stopped
                          WHERE stopped.turn_id=c.turn_id AND stopped.status='user_action')
        ORDER BY c.rowid""", (json.dumps(turn_ids),)).fetchall()
    if not rows:
        return []
    matches = {}
    for term in library.query_all_in_transaction(db):
        for name in (term["title"], *term.get("aliases", ())):
            matches.setdefault(_term_key(name), []).append(term)
    identity = library.locations.current("pedia")["identity"] if library.locations else None

    cards = []
    for turn_id, candidate_id, digest, destination, context, result in rows:
        context, audit = json.loads(context), json.loads(result)
        decisions = dict(db.execute("SELECT term_key,decision FROM strict_delivery_suggestion_decisions WHERE candidate_id=?",
                                    (candidate_id,)))
        suggestions = {}
        for omission in audit.get("omissions", ()):
            finding = omission["finding"]
            title = finding.get("term", "").strip()
            proposed = omission.get("proposed_content")
            if title and isinstance(proposed, str) and proposed.strip():
                suggestions.setdefault(_term_key(title), []).append((title, proposed.strip(), finding["quote"], omission["reason"]))
        for key, occurrences in suggestions.items():
            title = occurrences[0][0]
            existing = sorted({term["card_id"]: term for term in matches.get(key, [])}.values(),
                              key=lambda term: term["card_id"])
            unavailable = not scoped and bool(context.get("pedia_identity") and context["pedia_identity"] != identity)
            snapshot = [(term["card_id"], term["version"]) for term in existing]
            revision = hashlib.sha256(json.dumps([identity, digest, key, snapshot]).encode()).hexdigest()
            cards.append({
                "candidate_id": candidate_id, "turn_id": turn_id, "term_key": key, "title": title,
                "certainty": "open", "revision": revision, "decision": decisions.get(key, "pending"),
                "proposed_content": "\n\n".join(dict.fromkeys(row[1] for row in occurrences)),
                "quotes": list(dict.fromkeys(row[2] for row in occurrences)),
                "reason": "\n".join(dict.fromkeys(row[3] for row in occurrences)),
                "destination": destination, "unavailable": unavailable,
                "original": "\n\n".join(term["content"] for term in existing) if existing else None,
                "existing_id": existing[0]["card_id"] if len(existing) == 1 else None,
            })
    return cards


def list_suggestions(library, turns, *, workspace=None):
    turn_ids = [turn["turn_id"] for turn in turns if turn["status"] == "completed"]
    if not turn_ids:
        return []
    if workspace is None:
        with library.connect() as db, db:
            return _cards(db, library, turn_ids)

    locations = library.locations
    with locations.guard:
        targets = locations.active_pedias(workspace)
        if not targets:
            with library.connect() as db, db:
                return [{**card, "targets": [], "original": None, "existing_id": None}
                        for card in _cards(db, library, turn_ids, scoped=True)]
        previews = {}
        for target in targets:
            with locations.read_pedia(target["identity"]), library.connect() as db, db:
                for card in _cards(db, library, turn_ids, scoped=True):
                    key = (card["candidate_id"], card["term_key"])
                    preview = previews.setdefault(key, {**card, "targets": []})
                    preview["targets"].append({
                        "identity": target["identity"], "name": target["name"],
                        "revision": card["revision"], "original": card["original"],
                    })
        return list(previews.values())


def decide_suggestion(library, turn, selection, choice, *, token, workspace=None):
    if workspace is None or choice != "approve":
        return _decide(library, turn, selection, choice, token=token, scoped=workspace is not None)
    locations = library.locations
    with locations.guard:
        targets = locations.active_pedias(workspace)
        if not targets:
            raise CommandError("no_active_pedia", "请先激活一本百科。")
        target = selection.get("pedia_identity")
        if not target and len(targets) == 1:
            target = targets[0]["identity"]
        if target not in {pedia["identity"] for pedia in targets}:
            raise CommandError("invalid_pedia_target", "请选择一本当前已激活的百科。")
        with locations.read_pedia(target):
            return _decide(library, turn, selection, choice, token=token, scoped=True)


def _decide(library, turn, selection, choice, *, token, scoped):
    library.authorize(token)
    if choice not in ("approve", "skip") or turn["status"] != "completed":
        raise CommandError("invalid_suggestion_decision", "请选择已交付作品中的术语新增建议。")
    created = None
    with library.connect() as db, db:
        db.execute("BEGIN IMMEDIATE")
        card = next((item for item in _cards(db, library, [turn["turn_id"]], scoped=scoped)
                     if item["candidate_id"] == selection.get("candidate_id")
                     and item["term_key"] == selection.get("term_key")), None)
        if not card:
            raise CommandError("suggestion_changed", "术语建议已变更，请重新打开百科更新。")
        if card["decision"] != "pending":
            return card["decision"]
        if (not scoped or choice == "approve") and card["revision"] != selection.get("revision"):
            return "refreshed"
        if choice == "approve" and card["unavailable"]:
            raise CommandError("location_changed", "请切换回生成建议时的百科。")
        if choice == "approve" and card["original"] is None:
            from uuid import uuid5, NAMESPACE_URL
            operation = str(uuid5(NAMESPACE_URL, f"strict-suggestion:{card['candidate_id']}:{card['term_key']}"))
            created, changed = library.apply(db, "create", {
                "schema_version": 1, "operation_id": operation, "title": card["title"],
                "content": card["proposed_content"], "certainty": "open",
            }, token=token, origin="manual")
            if not changed:
                created = None
        decision = "approved" if choice == "approve" else "skipped"
        db.execute("INSERT INTO strict_delivery_suggestion_decisions VALUES(?,?,?)",
                   (card["candidate_id"], card["term_key"], decision))
    if created:
        library.notify_committed(created)
    return decision
