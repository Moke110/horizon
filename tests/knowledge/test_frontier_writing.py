import pytest

from hostrun.agent_service import CommandError
from hostrun.domain_operations import _DesktopOperations
from library.pedia.knowledge_cards import KnowledgeCardService
from tests.support.legacy_materials import seed_source


def command(operation, **fields):
    return {"schema_version": 1, "operation_id": operation, **fields}


def test_frontier_summary_is_required_and_checked_before_review(tmp_path):
    lib = _DesktopOperations(KnowledgeCardService(tmp_path, token="owner"), token="owner")
    gui = {"token": "owner", "origin": "gui"}
    with pytest.raises(CommandError, match="摘要必填"):
        lib.request_frontier("create", command("missing", question="What remains unknown?"), **gui)
    with pytest.raises(CommandError, match="101 / 100"):
        lib.request_frontier("create", command("too-long", question="What remains unknown?",
                                               description="word" + " word" * 100), **gui)
    with pytest.raises(CommandError, match="摘要"):
        lib.request_frontier("create", command("sources", question="What remains unknown?",
                                               description="Context.\n\n参考资料：原文"), **gui)
    description = "word" + " word" * 99
    lib.request_frontier("create", command("good", question="What remains unknown?", description=description), **gui)
    saved, = lib.decide("good", "confirm", **gui)["results"]
    assert saved["description"] == description
    assert lib.list_progress(saved["frontier_id"], token="owner") == []


@pytest.mark.parametrize("old_text", ["", "word" + " word" * 101])
def test_legacy_frontier_summary_is_kept_through_unrelated_edit(tmp_path, old_text):
    lib = _DesktopOperations(KnowledgeCardService(tmp_path, token="owner"), token="owner")
    gui = {"token": "owner", "origin": "gui"}
    with lib.library.connect() as db, db:
        db.execute("BEGIN IMMEDIATE")
        old, _ = lib.library.apply_frontier(
            db, "create", command("restored", question="Original question?", description=old_text),
            token="owner", now=1, import_id="f-5d0134537890a1234567890000000012", preserve_historical_content=True,
        )
    lib.request_frontier("update", command("resolve", frontier_id=old["frontier_id"], expected_version=1,
                                           question="Improved question?", status="resolved",
                                           description=old_text), **gui)
    changed, = lib.decide("resolve", "confirm", **gui)["results"]
    assert changed["description"] == old_text
    assert changed["resolved_at"] is not None
    with pytest.raises(CommandError, match="摘要必填"):
        lib.request_frontier("update", command("clear", frontier_id=old["frontier_id"],
                                               expected_version=2, description=" "), **gui)


def test_progress_counts_utf8_bytes_and_preserves_source_order(tmp_path):
    lib = _DesktopOperations(KnowledgeCardService(tmp_path, token="s"), token="s")
    gui = {"token": "s", "origin": "gui"}
    lib.request_frontier("create", command("frontier", question="What remains open?",
                                           description="The scope of the open question."), **gui)
    saved, = lib.decide("frontier", "confirm", **gui)["results"]
    fields = {"frontier_id": saved["frontier_id"]}
    sources = [seed_source(lib, title=f"证据 {i}", label="来源", url=f"https://example.com/{i}")["source_id"]
               for i in range(2)]
    with pytest.raises(CommandError, match="12000 字节"):
        lib.request_progress("create", command("oversize", content="界" * 4001, **fields), **gui)
    with pytest.raises(CommandError, match="32 个"):
        lib.request_progress("create", command("sources", content="New evidence",
                                               source_ids=[str(i) for i in range(33)], **fields), **gui)
    lib.request_progress("create", command("good-progress", content="界" * 4000,
                                          source_ids=sources[::-1], **fields), **gui)
    row, = lib.decide("good-progress", "confirm", **gui)["results"]
    assert len(row["content"].encode("utf-8")) == 12000
    assert row["source_ids"] == sources[::-1]
    assert row["progress_id"] and row["version"] == 1 and row["updated_at"] == row["created_at"]
