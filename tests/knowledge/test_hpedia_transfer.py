from hostrun.agent_service import AgentService
from library.pedia.knowledge_cards import KnowledgeCardService
from hostrun.domain_operations import _DesktopOperations

AUTH = {"token": "local"}
GUI = {**AUTH, "origin": "gui"}


def workspace(home):
    AgentService(home, **AUTH)
    return _DesktopOperations(KnowledgeCardService(home, **AUTH), **AUTH)


def add_term(lib, op, name):
    lib.request("create", {"schema_version": 1, "operation_id": op, "title": name, "content": "definition"}, **GUI)
    return lib.decide(op, "confirm", **GUI)["results"][0]["card_id"]


def test_confirm_import_retains_ids_and_repeated_import_skips(tmp_path):
    source, dest = [workspace(tmp_path / name) for name in ("source", "dest")]
    term = add_term(source, "first", "共享名称")
    other = add_term(dest, "second", "共享名称")
    package = source.export_entries(**AUTH)
    card = dest.request_import("import", package, **GUI)
    assert card["items"][0]["status"] == "create"
    assert len(dest.list(**AUTH)) == 1
    assert dest.decide_import("import", {}, **GUI)["status"] == "confirmed"
    assert {t["card_id"] for t in dest.list(**AUTH)} == {term, other}
    assert dest.request_import("again", package, **GUI)["items"][0]["status"] == "skip"


def test_select_local_or_incoming_after_reviewing_field_diff(tmp_path):
    source = workspace(tmp_path)
    term = add_term(source, "create", "原名称")
    package = source.export_entries(**AUTH)
    package["entries"][0]["content"]["title"] = "导入名称"
    card = source.request_import("review", package, **GUI)
    item, = card["items"]
    assert item["diff"] == {"title": {"local": "原名称", "incoming": "导入名称"}}
    source.decide_import("review", {term: "local"}, **GUI)
    assert source.view(term, **AUTH)["title"] == "原名称"
    source.request_import("review2", package, **GUI)
    source.decide_import("review2", {term: "incoming"}, **GUI)
    assert source.view(term, **AUTH)["title"] == "导入名称"


def test_conflicting_bodies_hold_dependent_questions_only(tmp_path):
    source, dest = [workspace(tmp_path / name) for name in ("source", "dest")]
    term = add_term(source, "term", "冲突术语")
    independent = add_term(source, "other", "独立术语")
    source.request_question("create", {"operation_id": "question", "schema_version": 1,
        "prompt": "含义？", "answer": f"[[term:{term}]]"}, **GUI)
    question = source.decide("question", "confirm", **GUI)["results"][0]["question_id"]
    package = source.export_entries(**AUTH)
    bad = next(entry for entry in package["entries"] if entry["id"] == term)
    bad["kind"] = "frontier"
    card = dest.request_import("batch", package, **GUI)
    assert {item["id"]: item["status"] for item in card["items"]} == {
        independent: "create", term: "conflict", question: "blocked"}
    dest.decide_import("batch", {}, **GUI)
    assert [card["card_id"] for card in dest.list(**AUTH)] == [independent]


def test_roundtrip_cyclic_term_relations_and_full_question_reference(tmp_path):
    source, dest = [workspace(tmp_path / name) for name in ("source", "dest")]
    a = add_term(source, "one", "甲")
    b = add_term(source, "two", "乙")
    for term, target in [(a,b), (b,a)]:
        op = "link" + term
        source.request("update", {"schema_version": 1, "operation_id": op, "card_id": term,
            "expected_version": 1, "relations": [target]}, **GUI)
        source.decide(op, "confirm", **GUI)
    source.request_question("create", {"operation_id": "ask", "schema_version": 1,
        "prompt": "什么是甲？", "answer": f"[[term:{a}]]"}, **GUI)
    question = source.decide("ask", "confirm", **GUI)["results"][0]["question_id"]
    source.request_frontier("create", {"operation_id":"front", "question":"前沿", "description":"关注的问题及范围。"}, **GUI)
    frontier = source.decide("front", "confirm", **GUI)["results"][0]["frontier_id"]
    card = dest.request_import("batch", source.export_entries(**AUTH), **GUI)
    assert all(item["status"] == "create" for item in card["items"])
    dest.decide_import("batch", {}, **GUI)
    assert dest.view(a, **AUTH)["relations"] == [b]
    assert dest.view(b, **AUTH)["relations"] == [a]
    assert dest.view_question(question, **AUTH)["term_ids"] == [a]
    assert dest.view_frontier(frontier, **AUTH)["question"] == "前沿"


def test_legacy_question_package_reimports_without_reintroducing_inline_links(tmp_path):
    source, dest = [workspace(tmp_path / name) for name in ("source", "dest")]
    term = add_term(source, "term", "术语")
    source.request_question("create", {"operation_id": "question", "schema_version": 1,
        "prompt": "问题", "answer": "答案", "term_ids": [term]}, **GUI)
    question = source.decide("question", "confirm", **GUI)["results"][0]["question_id"]
    package = source.export_entries(**AUTH)
    legacy = next(entry["content"] for entry in package["entries"] if entry["id"] == question)
    legacy.pop("term_ids")
    legacy["answer"] = f"答案 [[term:{term}]]"

    dest.request_import("import", package, **GUI)
    dest.decide_import("import", {}, **GUI)
    result = dest.view_question(question, **AUTH)
    assert result["answer"] == "答案 术语" and result["term_ids"] == [term]
    assert all(entry["status"] == "skip" for entry in dest.request_import("again", package, **GUI)["items"])


def test_deleted_ids_require_explicit_individual_restoration(tmp_path):
    lib = workspace(tmp_path)
    term = add_term(lib, "term", "术语")
    lib.request_question("create", {"operation_id": "ask", "schema_version": 1,
        "prompt": "问题", "answer": f"[[term:{term}]]"}, **GUI)
    question = lib.decide("ask", "confirm", **GUI)["results"][0]["question_id"]
    lib.request_frontier("create", {"operation_id": "front", "question": "前沿", "description": "关注的问题及范围。"}, **GUI)
    frontier = lib.decide("front", "confirm", **GUI)["results"][0]["frontier_id"]
    package = lib.export_entries(**AUTH)
    for identity, field, request in [(term,"card_id",lib.request),(question,"question_id",lib.request_question),
                                    (frontier,"frontier_id",lib.request_frontier)]:
        op = "delete" + identity
        request("delete", {"operation_id":op,"schema_version":1,field:identity,"expected_version":1}, **GUI)
        lib.decide(op,"confirm", **GUI)
        assert lib.deleted_entries(**AUTH)[identity] == "条目已删除"
    lib = workspace(tmp_path)
    assert lib.export_entries(**AUTH)["entries"] == []
    card = lib.request_import("restore", package, **GUI)
    assert [item["status"] for item in card["items"]] == ["restore"] * 3
    assert len(lib.deleted_entries(**AUTH)) == 3
    lib.decide_import("restore", {term:"restore",question:"restore",frontier:"skip"}, **GUI)
    assert lib.view_question(question, **AUTH)["term_ids"] == [term]
    assert lib.view(term, **AUTH)["version"] > 1
    assert lib.deleted_entries(**AUTH) == {frontier:"条目已删除"}
    lib.request_import("last", package, **GUI)
    lib.decide_import("last", {frontier:"restore"}, **GUI)
    assert lib.view_frontier(frontier, **AUTH)["version"] > 1
    assert lib.deleted_entries(**AUTH) == {}

def test_import_reconciles_status_and_content_of_archived_terms(tmp_path):
    lib = workspace(tmp_path)
    identity = add_term(lib, "term", "old")
    package = lib.export_entries(**AUTH)
    for op, status in enumerate(("archived", "archived", "active")):
        title = f"new-{op}"
        package["entries"][0]["content"].update(status=status,title=title)
        preview = lib.request_import(str(op), package, **GUI)
        if status == "archived":
            assert preview["items"][0]["status"] == "blocked"
            assert lib.view(identity, **AUTH)["title"] == "old"
            continue
        lib.decide_import(str(op), {identity:"incoming"}, **GUI)
        term = lib.view(identity, **AUTH)
        assert (term["status"],term["title"],term["known"]) == (status,title,status=="active")


def test_import_discards_legacy_term_citations(tmp_path):
    source, dest = [workspace(tmp_path / name) for name in ("source", "dest")]
    bad = add_term(source, "bad", "missing citation")
    good = add_term(source, "good", "independent")
    package = source.export_entries(**AUTH)
    entry = next(item for item in package["entries"] if item["id"] == bad)
    entry["content"]["sources"] = [{"material_id":"missing","locator":"p1","excerpt":"some text"}]
    card = dest.request_import("batch",package,**GUI)
    assert {item["id"]:item["status"] for item in card["items"]} == {bad:"create",good:"create"}
    dest.decide_import("batch", {}, **GUI)
    assert {term["card_id"] for term in dest.list(**AUTH)} == {bad,good}
    assert all("sources" not in entry["content"] for entry in dest.export_entries(**AUTH)["entries"])

def test_import_flags_fields_but_explicit_backup_restore_preserves_legacy_text(tmp_path):
    source, dest = [workspace(tmp_path / name) for name in ("source", "dest")]
    term = add_term(source, "reference", "示例术语")
    long_term = " a" * 101
    long_answer = " a" * 501
    qna = "q-" + "1" * 32
    frontier = "f-" + "2" * 32
    package = {"schema_version":1, "entries":[
        {"kind":"term","id":term,"content":{"title":"示例术语","content":long_term,"aliases":[]}},
        {"kind":"question","id":qna,"content":{"prompt":"示例问题","answer":long_answer,"term_ids":[term]}},
        {"kind":"frontier","id":frontier,"content":{"question":"示例关注问题","description":""}},
    ]}
    review = dest.request_import("ordinary", package, **GUI)
    errors = {item["id"]:item["writing_issues"] for item in review["items"]}
    assert errors[term]["content"]["limit"] == 100
    assert errors[qna]["answer"]["limit"] == 500
    assert "description" in errors[frontier]
    assert not dest.list(**AUTH)
    dest.decide_import("ordinary", None, **GUI)

    restore = dest.request_import("backup", {**package,"mode":"restore"}, **GUI)
    assert all(item["status"]=="create" for item in restore["items"])
    dest.decide_import("backup", {}, **GUI)
    assert dest.view(term, **AUTH)["content"] == long_term
    assert dest.view_question(qna, **AUTH)["answer"] == long_answer
    assert dest.view_frontier(frontier, **AUTH)["description"] == ""

    exported = {item["id"]:item["content"] for item in dest.export_entries(**AUTH)["entries"]}
    assert exported[qna]["answer"] == long_answer
    assert exported[frontier]["description"] == ""

    corrected = workspace(tmp_path / "corrected")
    corrected_fields = [{**entry, "content": {**entry["content"], **fields}}
                        for entry, fields in zip(package["entries"], (
                            {"content":" a" * 100}, {"answer":"a" + " a" * 499}, {"description":"短摘要。"}
                        ), strict=True)]
    result = corrected.request_import("ordinary-fixed", {**package,"entries":corrected_fields}, **GUI)
    assert all(item["status"]=="create" for item in result["items"])
    corrected.decide_import("ordinary-fixed", {}, **GUI)
    assert corrected.view(term, **AUTH)["content"] == " a" * 100
    assert corrected.view_question(qna, **AUTH)["answer"] == "a" + " a" * 499
    assert corrected.view_frontier(frontier, **AUTH)["description"] == "短摘要。"

def test_import_identifies_unavailable_term_and_detached_source_fields(tmp_path):
    dest = workspace(tmp_path / "dest")
    term = add_term(dest, "existing", "有效术语")
    qna = "q-" + "9" * 32
    entry = {"kind":"question","id":qna,"content":{
        "prompt":"说明是什么？","answer":"简短说明。","term_ids":["t-" + "8"*32],
        "legacy_sources":"参考资料：应由备份恢复保存",
    }}
    package = {"schema_version":1,"entries":[entry]}
    first = dest.request_import("detached-source", package, **GUI)
    assert set(first["items"][0]["writing_issues"]) == {"legacy_sources", "term_ids"}
    del entry["content"]["legacy_sources"]
    second = dest.request_import("missing-term", package, **GUI)
    assert "term_ids" in second["items"][0]["writing_issues"]
    entry["content"]["term_ids"] = [term]
    third = dest.request_import("corrected", package, **GUI)
    assert third["items"][0]["status"] == "create"
    dest.decide_import("corrected", {}, **GUI)
    assert dest.view_question(qna, **AUTH)["term_ids"] == [term]
    wrong_kind = {**entry, "id":"q-"+"a"*32,
                  "content":{**entry["content"], "term_ids":[qna]}}
    wrong = dest.request_import("wrong-kind", {**package,"entries":[wrong_kind]}, **GUI)
    assert "term_ids" in wrong["items"][0]["writing_issues"]
