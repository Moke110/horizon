import pytest

from hostrun.agent_service import CommandError
from hostrun.domain_operations import _DesktopOperations
from library.pedia.knowledge_cards import KnowledgeCardService


def term(operation, **fields):
    return {"schema_version": 1, "operation_id": operation, **fields}


def test_term_definition_uses_fixed_limit_in_gui_and_agent_approval(tmp_path):
    cards = KnowledgeCardService(tmp_path, token="owner")
    librarian = _DesktopOperations(cards, token="owner")
    definition = " term" * 100
    accepted = cards.create(term("first", title="linear model", aliases=["线性模型", "Linéaire"],
                                 content=definition), token="owner")
    assert accepted["content"] == definition
    with pytest.raises(CommandError, match="101 / 100"):
        librarian.request("update", term("invalid", card_id=accepted["card_id"], expected_version=1,
                                        content=definition + " term"), token="owner", origin="agent:writer")
    assert cards.view(accepted["card_id"], token="owner")["version"] == 1


def test_grandfathered_long_term_can_update_an_unrelated_field(tmp_path):
    cards = KnowledgeCardService(tmp_path, token="owner")
    definition = " term" * 101
    with cards._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        old, _ = cards.apply_in_transaction(
            db, "create", term("restored", title="Original", content=definition),
            token="owner", import_id="t-ffe01234567890000000000000000000", preserve_historical_content=True,
        )
    changed = cards.update(term("rename", card_id=old["card_id"], expected_version=1,
                                title="New name", content=definition), token="owner")
    assert changed["content"] == definition
    with pytest.raises(CommandError, match="102 / 100"):
        cards.update(term("cannot-expand", card_id=old["card_id"], expected_version=2,
                          content=definition + " term"), token="owner")


def test_term_names_and_definition_keep_lists_in_structured_fields(tmp_path):
    cards = KnowledgeCardService(tmp_path, token="owner")
    with pytest.raises(CommandError, match="独立称谓"):
        cards.create(term("bad-alias", title="Linear Model", aliases=["线性模型\nModèle linéaire"],
                          content="A model linear in its parameters."), token="owner")
    with pytest.raises(CommandError, match="结构化字段"):
        cards.create(term("bad-relation", title="Linear Model",
                          content="A model linear in its parameters.\n关联术语：回归"), token="owner")
