import pytest

from hostrun.desktop_services.strict_delivery import review_batches, target_snapshot, write_reviewed
from hostrun.desktop_services.term_review import ReviewRequired


def test_two_review_directions_cover_same_bytes_and_associated_terms():
    calls = []

    def check(request):
        calls.append(request)
        differences = [{"item_id": "question", "quote": "A conclusion.", "reason": "Another answer"}]
        return {"findings": differences if request["direction"] == "qna" else []}

    findings = review_batches(
        b"A conclusion.", [{"card_id": "term", "title": "Conclusion", "content": "Outcome"}],
        [{"question_id": "question", "question": "What follows?", "answer": "Nothing", "term_ids": ["term"]}], check
    )
    assert [(call["direction"], call["passage"]) for call in calls] == [
        ("term", "A conclusion."), ("qna", "A conclusion.")
    ]
    assert calls[1]["items"][0]["terms"][0]["card_id"] == "term"
    assert findings == [{"direction": "qna", "item_id": "question", "quote": "A conclusion.", "reason": "Another answer"}]


def test_user_target_edit_pauses_same_version_write(tmp_path):
    target = tmp_path / "report.md"
    target.write_bytes(b"before")
    snapshot = target_snapshot(target)
    target.write_bytes(b"user edits")
    with pytest.raises(ReviewRequired, match="已变更"):
        write_reviewed(target, snapshot, b"approved")
    assert target.read_bytes() == b"user edits"


def test_same_approved_content_is_written_once(tmp_path):
    target = tmp_path / "report.md"
    snapshot = target_snapshot(target)
    write_reviewed(target, snapshot, b"same version")
    write_reviewed(target, snapshot, b"same version")
    assert target.read_bytes() == b"same version"


@pytest.mark.parametrize("repeat", [False, True])
def test_receipts_withhold_candidate_until_both_reviews_and_release_original(tmp_path, monkeypatch, repeat):
    from types import SimpleNamespace
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services import strict_delivery

    home = tmp_path / "data"
    home.mkdir()
    service = AgentService(home, token="token")
    turn = service.begin_turn({"schema_version": 1, "operation_id": "turn", "expected_version": 1,
                               "draft": True, "precision": "strict", "text": "Show result"},
                              token="token")
    worker = SimpleNamespace(service=service, service_token="token", home=home, task_id=turn["task_id"],
                             library_locations=None)

    def candidate(text, suffix, previous=None, verifies=None):
        import json
        envelope = {"prompt": "Prepare the original requested result"}
        if previous:
            envelope["supersedes"] = previous
        if verifies:
            envelope["verifies"] = verifies
        child = service.start_child({"schema_version": 1, "operation_id": "start-" + suffix,
                                     "task_id": turn["task_id"], "input_version": turn["input_version"],
                                     "role": "char-executor", "input_text": json.dumps(envelope)}, token="token")
        return service.finish_child({"schema_version": 1, "operation_id": "finish-" + suffix,
                                    "expected_version": child["version"], "child_id": child["child_id"],
                                    "status": "succeeded", "candidate": verifies is None, "result": text}, token="token")

    seen = []

    def check(worker, request):
        seen.append((request["direction"], request["passage"]))
        if request["direction"] == "term" and request["passage"] == "Undefined jargon.":
            return {"findings": [{"item_id": None, "term": "jargon", "quote": "Undefined jargon.",
                                  "reason": "Domain term not explained"}]}
        return {"findings": []}

    monkeypatch.setattr(strict_delivery, "_check", check)
    initial = candidate("Undefined jargon.", "first")
    delivery = strict_delivery.StrictDelivery(worker, turn)
    receipt = delivery.stage(initial)
    assert receipt["term_review_required"] and "result" not in receipt
    assert delivery.review(initial["child_id"])["term_review"]["decision"] == "differences"
    with pytest.raises(ReviewRequired):
        delivery.result("Main's rewritten text")
    from cache.task_cache import TaskCache
    import json
    ref = TaskCache(home, task=turn).put(b"Source establishes a substantive error", "text/plain")["cache_ref"]
    report = {"checks": [{"index": 0, "classification": "no_difference", "hard_error": True,
                          "reason": "Source proves the draft wrong", "reason_key": "source-error",
                          "evidence": {"kind": "original", "cache_ref": ref, "source": "https://example.test",
                                       "quote": "Source establishes a substantive error"}}]}
    verified = candidate(json.dumps(report), "audit", verifies=initial["child_id"])
    audit = delivery.record_audit(initial["child_id"], verified)
    assert audit["decision"] == "rebuild"
    assert delivery.record_audit(initial["child_id"], verified) == audit
    assert delivery.rebuild_context(initial["child_id"])["goal"] == "Show result"
    rebuilt = candidate("Undefined jargon." if repeat else "Exact approved answer.",
                        "second", previous=initial["child_id"])
    delivery.stage(rebuilt)
    with pytest.raises(ReviewRequired):
        delivery.result("Main's rewritten text")
    result = delivery.review(rebuilt["child_id"])
    resumed = strict_delivery.StrictDelivery(worker, turn)
    assert resumed.review(rebuilt["child_id"]) == result
    if repeat:
        assert result["term_review"]["decision"] == "differences"
        verified_again = candidate(json.dumps(report), "audit-second", verifies=rebuilt["child_id"])
        assert resumed.record_audit(rebuilt["child_id"], verified_again)["decision"] == "user_action"
        message = resumed.result("Main's rewritten text")
        assert "Show result" in message and "Source proves the draft wrong" in message and "2" in message
        assert "Main's rewritten text" not in message and "Undefined jargon." not in message
        return
    assert result["term_review"]["decision"] == "approved"
    assert resumed.result("Main's rewritten text") == "Exact approved answer."
    assert seen == [("term", "Undefined jargon."), ("qna", "Undefined jargon."),
                    ("term", "Exact approved answer."), ("qna", "Exact approved answer.")]
