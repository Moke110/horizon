from tests.support.legacy_materials import seed_pasted
import json
import re

import pytest

from hostrun.agent_service import AgentService, CommandError
from hostrun.desktop_bridge import librarian_question_command
from library.pedia.knowledge_cards import KnowledgeCardService
from hostrun.knowledge_themes import KnowledgeThemeService
from hostrun.domain_operations import _DesktopOperations
from library.archive.library_materials import MaterialsService
from library.pedia.database import pedia_execute


TOKEN = "acceptance"


def test_question_uses_ordered_unique_whole_entry_terms(tmp_path):
    cards = KnowledgeCardService(tmp_path, token=TOKEN)
    librarian = _DesktopOperations(cards, token=TOKEN)
    first, second = [
        cards.create({"schema_version": 1, "operation_id": label, "title": label,
                      "content": "术语正文"}, token=TOKEN)["card_id"]
        for label in ("甲", "乙")
    ]
    command = {"schema_version": 1, "operation_id": "question", "prompt": "为何如此？",
               "answer": "答案正文。", "term_ids": [first, second, first]}
    librarian.request_question("create", command, token=TOKEN, origin="gui")
    result, = librarian.decide("question", "confirm", token=TOKEN, origin="gui",
                              expected_entity="question")["results"]
    assert result["term_ids"] == [first, second]
    assert result["prompt"] == command["prompt"] and result["answer"] == command["answer"]
    assert _DesktopOperations(KnowledgeCardService(tmp_path, token=TOKEN), token=TOKEN).view_question(
        result["question_id"], token=TOKEN) == result

    identity = result["question_id"]
    legacy = {**result, "term_ids": [first],
              "prompt": f"题目 [[term:{first}]]", "answer": f"解释 [[term:{second}]]，再见 [[term:{first}]]。"}
    with cards._connect() as db:
        pedia_execute(db, "UPDATE {pedia}.hpedia_questions SET result=? WHERE question_id=?",
                      (json.dumps(legacy), identity))
    assert librarian.view_question(identity, token=TOKEN)["term_ids"] == [first, second]
    edit = {"schema_version": 1, "operation_id": "edit-legacy", "question_id": identity,
            "expected_version": 1, "term_ids": [second]}
    with pytest.raises(PermissionError):
        librarian.request_question("update", edit, token="wrong", origin="gui")
    with pytest.raises(CommandError, match="已更新"):
        librarian.request_question("update", {**edit, "expected_version": 0}, token=TOKEN, origin="gui")
    with pytest.raises(CommandError, match="不存在"):
        librarian.request_question("update", {**edit, "term_ids": ["missing"]}, token=TOKEN, origin="gui")
    librarian.request_question("update", edit, token=TOKEN, origin="gui")
    librarian.decide("edit-legacy", "confirm", token=TOKEN, origin="gui", expected_entity="question")
    updated = _DesktopOperations(KnowledgeCardService(tmp_path, token=TOKEN), token=TOKEN).view_question(
        identity, token=TOKEN)
    assert updated["term_ids"] == [second]
    assert updated["prompt"] == "题目 甲" and updated["answer"] == "解释 乙，再见 甲。"


def test_cutover_preserves_terms_and_sources_and_confirms_the_first_question(tmp_path):
    cards = KnowledgeCardService(tmp_path, token=TOKEN)
    term = cards.create({"schema_version": 1, "operation_id": "term",
                         "title": "测试光谱", "content": "测试术语释义。"}, token=TOKEN)
    assert re.fullmatch(r"t-[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}", term["card_id"])
    themes = KnowledgeThemeService(tmp_path, token=TOKEN, cards=cards)
    themes.create({"schema_version": 1, "operation_id": "old",
                   "judgement": "开发阶段命题", "related_cards": [], "evidence": []}, token=TOKEN)
    materials = MaterialsService(tmp_path, token=TOKEN)
    material = seed_pasted(materials,{"schema_version": 1, "operation_id": "source",
                                        "title": "测试资料", "text": "原始资料", "source_label": "测试"}, token=TOKEN)

    AgentService(tmp_path, token=TOKEN)
    librarian = _DesktopOperations(cards, token=TOKEN)
    assert themes.list(token=TOKEN) == []
    assert librarian.view(term["card_id"], token=TOKEN) == term
    assert materials.list_summaries(token=TOKEN)[0]["material_id"] == material["material_id"]

    def bridge(action, **fields):
        return librarian_question_command(librarian, {"action": action, **fields},
                                          token=TOKEN, origin="gui")

    assert bridge("question_list") == ("question_list", [])
    proposal = {"schema_version": 1, "operation_id": "first", "prompt": "如何定义这个现象？",
                "answer": "这是一个没有引用的回答。"}
    with pytest.raises(CommandError, match="术语"):
        bridge("question_create", **proposal)
    proposal["answer"] = "参见 [[term:" + term["card_id"] + "]]。"
    kind, confirmation = bridge("question_create", **proposal)
    assert kind == "question_confirmation"
    assert confirmation["status"] == "pending"
    assert bridge("question_list") == ("question_list", [])
    _, result = bridge("question_confirm", operation_id="first", choice="confirm")
    question, = result["results"]
    assert re.fullmatch(r"q-[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}", question["question_id"])
    assert question["certainty"] == term["certainty"] == "probable"
    assert question["kind"] == "qna"
    assert question["question"] == proposal["prompt"]
    assert question["term_ids"] == [term["card_id"]]
    assert question["prompt"] == proposal["prompt"]
    assert question["answer"] == "参见 测试光谱。"
    AgentService(tmp_path, token=TOKEN)  # A restart does not clear first questions.
    assert bridge("question_open", question_id=question["question_id"])[1] == question
    with pytest.raises(CommandError, match="只有白板"):
        bridge("question_create", **{**proposal, "operation_id": "bad-link",
                                    "prompt": f"[[question:{question['question_id']}]]"})
    term_archive = {"schema_version": 1, "operation_id": "retire-term",
                    "card_id": term["card_id"], "expected_version": 1}
    with pytest.raises(CommandError, match="无效的术语变更"):
        librarian.request("archive", term_archive, token=TOKEN, origin="gui")
    edit = {"schema_version": 1, "operation_id": "edit", "question_id": question["question_id"],
            "expected_version": 1, "prompt": "改后的题干"}
    bridge("question_update", **edit)
    assert bridge("question_open", question_id=question["question_id"])[1] == question
    with pytest.raises(CommandError, match="确认"):
        bridge("question_update", **{**edit, "operation_id": "overlap"})
    bridge("question_confirm", operation_id="edit", choice="reject")
    bridge("question_update", schema_version=1, operation_id="change-qna",
           question_id=question["question_id"], expected_version=1,
           question="更新问答题干", certainty="open", tracked=False)
    _, changed = bridge("question_confirm", operation_id="change-qna", choice="confirm")
    updated, = changed["results"]
    assert updated["question"] == "更新问答题干"
    assert updated["answer"] == question["answer"]
    assert updated["term_ids"] == question["term_ids"]
    assert (updated["certainty"], updated["tracked"]) == ("open", False)
    AgentService(tmp_path, token=TOKEN)
    reopened = bridge("question_open", question_id=question["question_id"])[1]
    assert reopened == updated
    bridge("question_delete", **{key: value for key, value in edit.items() if key != "prompt"} |
           {"operation_id": "delete", "expected_version": 2})
    bridge("question_confirm", operation_id="delete", choice="confirm")
    assert bridge("question_list") == ("question_list", [])
    assert librarian.request("delete", term_archive, token=TOKEN, origin="gui")["status"] == "pending"


def test_agent_hpedia_question_is_confirmed_in_its_own_conversation(tmp_path):
    import queue

    from hostrun.desktop_worker import DesktopWorker
    from library.pedia.knowledge_cards import KnowledgeCardService
    from hostrun.domain_operations import _DesktopOperations

    token = "desktop"
    cards = KnowledgeCardService(tmp_path, token=token)
    term = cards.create({"schema_version": 1, "operation_id": "term",
                         "title": "光谱", "content": "光的频率成分。"}, token=token)
    worker = DesktopWorker()
    worker.home = tmp_path
    worker.service_token = token
    worker.task_id = "question-origin"
    worker.events = queue.Queue()
    receipt = worker._term_request({"type": "question_request", "action": "create", "requestId": "question",
        "testData": True, "fields": {"prompt": "解释 [[term:" + term["card_id"] + "]]", "answer": "测试回答"}})
    assert (receipt["entity"], receipt["status"]) == ("question", "pending")
    librarian = _DesktopOperations(cards, token=token)
    assert librarian.list_questions(token=token) == []
    assert librarian.confirmations(token=token, origin="agent:question-origin") == [receipt]
    result = librarian.decide("question", "confirm", token=token, origin="agent:question-origin")
    assert result["results"][0]["tags"] == ["测试"]
    assert librarian.list_questions(token=token) == result["results"]

def test_legacy_uuid_and_reference_survive_reopening_librarian(tmp_path):
    import json
    import sqlite3
    import uuid
    from hostrun.knowledge_history import KnowledgeHistoryService
    from tests.support.legacy_terms import seed_legacy_term_receipt

    cards = KnowledgeCardService(tmp_path, token=TOKEN)
    old = str(uuid.uuid4()).upper()
    term = cards.create({"schema_version": 1, "operation_id": "seed", "title": "old",
                         "content": "definition"}, token=TOKEN)
    seed_legacy_term_receipt(cards, term)
    with sqlite3.connect(tmp_path / "horizon.sqlite3") as db:
        db.execute("UPDATE knowledge_cards SET card_id=?, result=?", (old,json.dumps({**term,"card_id":old})))
        db.execute("UPDATE knowledge_card_operations SET result=replace(result,?,?)", (term["card_id"],old))
        db.execute("CREATE TABLE keeper_proposals(proposal_id TEXT PRIMARY KEY, request TEXT, result TEXT)")
        proposal = {"changes":[{"kind":"card","id":old,"before":{"card_id":old}}]}
        db.execute("INSERT INTO keeper_proposals VALUES('proposal','request',?)", (json.dumps(proposal),))
        db.execute("INSERT INTO library_material_references VALUES('material',?,'hash',NULL)", ("card:"+old+":hash",))
    librarian = _DesktopOperations(cards, token=TOKEN)
    expected = "t-" + old.lower().replace("-", "")
    assert librarian.view(expected,token=TOKEN)["title"] == "old"
    history = KnowledgeHistoryService({"card": cards}).history(
        {"schema_version":1,"operation_id":"history","kind":"card","id":expected}, token=TOKEN)
    assert history["total"] == 1
    with sqlite3.connect(tmp_path / "horizon.sqlite3") as db:
        proposal = json.loads(db.execute("SELECT result FROM keeper_proposals").fetchone()[0])
        assert proposal["changes"] == [{"kind":"card","id":expected,"before":{"card_id":expected}}]
        assert db.execute("SELECT owner_id FROM library_material_references").fetchone() == ("card:"+expected+":hash",)
    assert _DesktopOperations(cards,token=TOKEN).list(token=TOKEN)[0]["card_id"] == expected

def test_ambiguous_legacy_term_stays_pending_until_librarian_choice(tmp_path):
    import json
    import sqlite3

    cards = KnowledgeCardService(tmp_path, token=TOKEN)
    for operation in ("first", "second"):
        cards.create({"schema_version": 1, "operation_id": operation, "title": "共享名称",
                      "content": operation}, token=TOKEN)
    AgentService(tmp_path, token=TOKEN)
    with sqlite3.connect(tmp_path / "horizon.sqlite3") as db:
        question = {"question_id":"legacy-question","version":1,"prompt":"问题",
                    "answer":"[[term:共享名称]]","term_ids":["共享名称"]}
        db.execute("INSERT INTO hpedia_questions VALUES(?,?)", ("legacy-question",json.dumps(question)))
    librarian = _DesktopOperations(cards, token=TOKEN)
    question, = librarian.list_questions(token=TOKEN)
    review, = librarian.migration_reviews(token=TOKEN)
    assert question["term_ids"] == ["共享名称"]
    assert {candidate["summary"] for candidate in review["candidates"]} == {"first","second"}
    package = librarian.export_entries(token=TOKEN)
    assert question["question_id"] not in [entry["id"] for entry in package["entries"]]
    assert [entry["id"] for entry in package["blocked"]] == [question["question_id"]]
    stale = review["candidates"][1]["id"]
    librarian.request("delete", {"schema_version":1,"operation_id":"delete-stale",
                      "card_id":stale,"expected_version":1}, token=TOKEN, origin="gui")
    librarian.decide("delete-stale","confirm",token=TOKEN,origin="gui")
    with pytest.raises(CommandError, match="候选"):
        librarian.decide_migration(review["id"], stale, token=TOKEN)
    librarian.decide_migration(review["id"], None, token=TOKEN)
    assert librarian.migration_reviews(token=TOKEN)[0]["deferred"]
    target = review["candidates"][0]["id"]
    librarian.decide_migration(review["id"], target, token=TOKEN)
    reopened = _DesktopOperations(cards, token=TOKEN)
    resolved, = reopened.list_questions(token=TOKEN)
    assert resolved["question_id"] == question["question_id"]
    assert resolved["answer"] == f"[[term:{target}]]"
    assert resolved["term_ids"] == [target]
    assert reopened.migration_reviews(token=TOKEN) == []
