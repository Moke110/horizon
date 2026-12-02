import json
from pathlib import Path

import pytest

from publisher.update_cards import build_update_card

SAMPLES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "update-cards"


def _load(name: str):
    push = json.loads((SAMPLES / "sample-push.json").read_text(encoding="utf-8"))
    item = json.loads((SAMPLES / f"{name}.item.json").read_text(encoding="utf-8"))
    index, total = item.pop("_index"), item.pop("_total")
    card = build_update_card(push, item, index, total)
    return index, total, card


def _buttons(card):
    column_set = next(e for e in card["body"]["elements"] if e["tag"] == "column_set")
    return [column["elements"][0] for column in column_set["columns"]]


def _markdown(card):
    return "\n".join(e["content"] for e in card["body"]["elements"] if e["tag"] == "markdown")


def test_every_sample_has_two_buttons_and_one_entity():
    for name in ("card-update", "proposition-update", "create-proposition"):
        index, total, card = _load(name)
        assert card["schema"] == "2.0"
        assert f"第 {index} / {total} 题" in card["header"]["title"]["content"]
        buttons = _buttons(card)
        assert [b["text"]["content"] for b in buttons] == ["同意全部", "拒绝全部"]
        assert [b["name"] for b in buttons] == ["agree_all", "reject_all"]
        for button in buttons:
            value = button["behaviors"][0]["value"]
            assert value["proposal_ids"]
            assert value["queue_item_id"]
        # One entity per card: the body opens with that entity's id or title.
        assert "subtitle" not in card["header"]


def test_card_update_shows_ontology_and_line_level_annotation_diff():
    _, _, card = _load("card-update")
    text = _markdown(card)
    assert "**`card_hmbs`**" in text.splitlines()[0]
    assert "PBG deaminase" in text
    assert "+ 📌 新证据" in text
    assert "第 3 页" in text
    assert "答完这一题才会发下一题" in text


def test_proposition_update_shows_page_and_does_not_repeat_evidence():
    _, _, card = _load("proposition-update")
    text = _markdown(card)
    assert "**`prop_hmbs_aip`**" in text.splitlines()[0]
    assert "改写命题标题" in text
    assert "改写命题综述" in text
    assert "新增证据" in text
    assert "立场：支持" in text
    assert "第 6 页" in text
    quote = "We show that HMBS loss increases delta-aminolevulinic acid"
    assert text.count(quote) == 1
    assert "第 3 页" in text


def test_create_proposition_shows_related_knowledge():
    _, _, card = _load("create-proposition")
    text = _markdown(card)
    assert text.startswith("**新建命题**")
    assert "card_hmbs" in text
    assert "card_heme_biosynthesis" in text
    assert "card_aip" in text


def test_review_card_has_adopt_buttons_and_stats():
    _, _, card = _load("proposal-review")
    text = _markdown(card)
    assert card["header"]["title"]["content"].startswith("命题综述更新 · 第 3 / 5 题")
    assert "**`prop_hmbs_aip`**" in text.splitlines()[0]
    assert "基于 4 条证据（支持 3 / 反证 1）" in text
    assert "本次改动 +6 / -2 行" in text
    assert "在知识库中查看" in text
    labels = [b["text"]["content"] for b in _buttons(card)]
    assert labels == ["采纳此版", "保持上一版"]
    assert [b["name"] for b in _buttons(card)] == ["adopt", "keep_previous"]


def test_empty_item_is_rejected():
    with pytest.raises(ValueError):
        build_update_card(
            {"push_id": "p", "paper_ids": []}, {"kind": "card_update"}, 1, 2
        )


def test_flat_item_shape_is_accepted():
    push = {
        "push_id": "p",
        "paper_ids": ["paper_1"],
        "paper": {"title": "A paper"},
    }
    item = {
        "kind": "card_update",
        "id": "q_demo",
        "target_type": "card",
        "target_id": "card_demo",
        "proposals": [
            {
                "proposal_id": "p_demo_01",
                "op": "add_card_ontology",
                "diff": {"op": "add", "path": "ontology", "value": "demo term"},
                "before": ["demo"],
                "after": ["demo", "demo term"],
                "rationale": "demo rationale",
                "confidence": 0.5,
                "evidence": {"paper_id": "paper_1", "page": None, "quote": "A quote from the abstract."},
            }
        ],
    }
    card = build_update_card(push, item, 2, 3)
    assert "第 2 / 3 题" in card["header"]["title"]["content"]
    assert "摘要" in _markdown(card)
    assert _buttons(card)[0]["behaviors"][0]["value"]["queue_item_id"] == "q_demo"
