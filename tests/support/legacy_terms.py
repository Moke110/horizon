"""Historical persisted term fixtures from before archive writes were retired."""
import json

from library.pedia.database import pedia_execute


def seed_term_sources(service, card):
    sources = [{"material_id": "retired-source", "excerpt": "Legacy excerpt", "locator": "Page 1"}]
    legacy = dict(card, sources=sources, provenance="sourced", source_pending=False)
    with service._connect() as db:
        pedia_execute(db, "UPDATE {pedia}.knowledge_cards SET result=? WHERE card_id=?",
                      (json.dumps(legacy), card["card_id"]))
        request, = pedia_execute(db, "SELECT request FROM {pedia}.knowledge_card_operations WHERE operation_id=?",
                                 (card["operation_id"],)).fetchone()
        request = json.loads(request)
        request["command"]["sources"] = sources
        pedia_execute(db, "UPDATE {pedia}.knowledge_card_operations SET request=?,result=? WHERE operation_id=?",
                      (json.dumps(request), json.dumps(legacy), card["operation_id"]))


def seed_archived_term(service, command, *, token):
    current = service.view(command["card_id"], token=token)
    assert current["version"] == command["expected_version"]
    result = dict(current, status="archived", known=False, version=current["version"] + 1,
                  operation_id=command["operation_id"], updated_at=int(service.clock()))
    request = {"action": "archive", "command": command}
    event = {"schema_version": 1, "type": "knowledge_card.archived", "card_id": current["card_id"],
             "operation_id": command["operation_id"], "version": result["version"]}
    with service._connect() as db:
        pedia_execute(db, "UPDATE {pedia}.knowledge_cards SET result=? WHERE card_id=?",
                      (json.dumps(result), current["card_id"]))
        pedia_execute(db, "INSERT INTO {pedia}.knowledge_card_operations VALUES(?,?,?)",
                      (command["operation_id"], json.dumps(request, sort_keys=True), json.dumps(result)))
        pedia_execute(db, "INSERT INTO {pedia}.knowledge_card_events(operation_id,event) VALUES(?,?)",
                      (command["operation_id"], json.dumps(event)))
    return result


def seed_legacy_term_receipt(service, card, *, reason=None):
    """Represent an operation receipt written before Term history was retired."""
    with service._connect() as db:
        request, = pedia_execute(
            db, "SELECT request FROM {pedia}.knowledge_card_operations WHERE operation_id=?",
            (card["operation_id"],)).fetchone()
        receipt = json.loads(request)
        receipt.pop("internal_receipt", None)
        if reason is not None:
            receipt["command"]["reason"] = reason
        pedia_execute(db, "UPDATE {pedia}.knowledge_card_operations SET request=? WHERE operation_id=?",
                      (json.dumps(receipt, sort_keys=True), card["operation_id"]))
