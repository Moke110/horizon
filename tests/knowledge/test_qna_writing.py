import pytest

from hostrun.agent_service import CommandError
from hostrun.domain_operations import _DesktopOperations
from library.pedia.knowledge_cards import KnowledgeCardService


def library(tmp_path):
    cards = KnowledgeCardService(tmp_path, token="owner")
    relation = cards.create({"schema_version": 1, "operation_id": "term", "title": "Related term",
                             "content": "A retained term."}, token="owner")
    return _DesktopOperations(cards, token="owner"), relation["card_id"]


def command(operation, **fields):
    return {"schema_version": 1, "operation_id": operation, **fields}


def test_qna_answer_limits_apply_before_a_review_can_be_created(tmp_path):
    librarian, term = library(tmp_path)
    answer = "word" + " word" * 499
    agent = {"token": "owner", "origin": "agent:writer"}
    valid = command("valid", prompt="Question?", answer=answer, term_ids=[term, term])
    librarian.request_question("create", valid, **agent)
    saved, = librarian.decide("valid", "confirm", **agent)["results"]
    assert saved["answer"] == answer
    assert saved["term_ids"] == [term]
    with pytest.raises(CommandError, match="501 / 500"):
        librarian.request_question("update", command(
            "too-long", question_id=saved["question_id"], expected_version=1, answer=answer + " word",
        ), **agent)
    with pytest.raises(CommandError, match="有效术语"):
        librarian.request_question("create", {**valid, "operation_id": "missing", "term_ids": []}, **agent)
    with pytest.raises(CommandError, match="不存在"):
        librarian.request_question("create", {**valid, "operation_id": "unknown", "term_ids": ["missing"]}, **agent)


@pytest.mark.parametrize("section", ["参考资料：一项来源", "## Sources\nsource note", "关联术语：一个术语"])
def test_new_qna_does_not_accept_a_source_or_term_list_in_its_answer(tmp_path, section):
    librarian, term = library(tmp_path)
    with pytest.raises(CommandError, match="正文"):
        librarian.request_question("create", command(
            "listed", prompt="Question?", answer=f"Direct answer.\n\n{section}", term_ids=[term],
        ), token="owner", origin="gui")


def test_legacy_qna_answer_preserved_until_direct_body_is_actually_rewritten(tmp_path):
    librarian, term = library(tmp_path)
    original = "word" + " word" * 505 + "\n\n参考资料：保留旧资料"
    with librarian.library.connect() as db, db:
        db.execute("BEGIN IMMEDIATE")
        old = librarian.library.apply_question(
            db, "create", command("restored", prompt="Old prompt?", answer=original, term_ids=[term]),
            import_id="q-5d0134537890a1234567890000000012", preserve_historical_content=True, now=1,
        )
    gui = {"token": "owner", "origin": "gui"}
    librarian.request_question("update", command("rename", question_id=old["question_id"],
                                                expected_version=1, prompt="Rephrased?"), **gui)
    changed, = librarian.decide("rename", "confirm", **gui)["results"]
    assert changed["answer"] == original
    librarian.request_question("update", command("shorten", question_id=old["question_id"],
                                                expected_version=2, answer="Direct answer."), **gui)
    changed, = librarian.decide("shorten", "confirm", **gui)["results"]
    assert changed["answer"] == "Direct answer."
    assert changed["legacy_sources"] == "参考资料：保留旧资料"
    exported = librarian.export_entries(token="owner")
    entry = next(item for item in exported["entries"] if item["id"] == old["question_id"])
    assert entry["content"]["legacy_sources"] == changed["legacy_sources"]
    destination = _DesktopOperations(KnowledgeCardService(tmp_path / "destination", token="owner"), token="owner")
    destination.request_import("restore", {**exported, "mode":"restore"}, **gui)
    destination.decide_import("restore", {}, **gui)
    restored = destination.view_question(old["question_id"], token="owner")
    assert restored["answer"] == changed["answer"]
    assert restored["legacy_sources"] == changed["legacy_sources"]
