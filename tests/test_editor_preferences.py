from library.writer_reference.editor_preferences import PreferenceService
from library.pedia.frontier import FrontierService


def test_writing_preferences_compare_scopes_and_keep_one_time_local(tmp_path):
    token = "launch"
    service = PreferenceService(tmp_path, token=token)
    frontier = FrontierService(tmp_path, token=token).create(
        {"schema_version": 1, "operation_id": "frontier", "question": "Research?",
         "hard_constraints": {}, "scope": {"text": "topic", "sources": ["arxiv"]}}, token=token)
    frontier_id = frontier["frontier_id"]
    assert service.effective(token=token)["length"]["value"] == "standard"
    service.change({"operation_id": "global", "action": "save", "key": "length",
                    "value": "concise", "expected_version": 0}, token=token)
    service.change({"operation_id": "scoped", "action": "save", "key": "length",
                    "value": "detailed", "frontier_id": frontier_id, "expected_version": 0}, token=token)
    reopened = PreferenceService(tmp_path, token=token)
    assert reopened.effective(token=token)["length"]["value"] == "concise"
    assert reopened.effective(frontier_id=frontier_id, token=token)["length"]["value"] == "detailed"
    assert reopened.effective(frontier_id=frontier_id, once={"length": "standard"},
                              token=token)["length"]["scope"] == "once"
    assert reopened.effective(frontier_id=frontier_id, token=token)["length"]["value"] == "detailed"


def test_stale_scope_reset_does_not_discard_a_concurrent_preference(tmp_path):
    import pytest
    from hostrun.agent_service import CommandError

    token = "launch"
    first = PreferenceService(tmp_path, token=token)
    other = PreferenceService(tmp_path, token=token)
    saved = first.change({"action": "save", "key": "length", "operation_id": "length",
                          "value": "concise", "expected_version": 0}, token=token)
    stale = {"action": "reset", "operation_id": "reset", "expected_revisions": {"length": saved["version"]}}
    added = other.change({"action": "save", "key": "structure", "operation_id": "structure",
                          "value": "sections", "expected_version": 0}, token=token)
    with pytest.raises(CommandError, match="已更新"):
        first.change(stale, token=token)
    assert other.effective(token=token)["structure"]["value"] == "sections"
    current = {**stale, "expected_revisions": {**stale["expected_revisions"], "structure": added["version"]}}
    assert first.change(current, token=token) == first.change(current, token=token)
    assert other.list(token=token)["preferences"] == []
