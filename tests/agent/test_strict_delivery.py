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
@pytest.mark.parametrize("outcome", ["approve", "decline", "refresh"])
def test_required_pedia_updates_refresh_and_commit_together(tmp_path, outcome):
    import json
    from types import SimpleNamespace

    from hostrun.desktop_services.strict_delivery import StrictDelivery
    from hostrun.domain_operations import _DesktopOperations
    from library.pedia.knowledge_cards import KnowledgeCardService

    service = KnowledgeCardService(tmp_path, token="test")
    library = _DesktopOperations(service, token="test").library
    terms = [service.create({"schema_version": 1, "operation_id": name, "title": name, "content": "Original"},
                            token="test") for name in ("First", "Second")]
    automatic = service.create({"schema_version": 1, "operation_id": "Third", "title": "Third",
                                "content": "Original", "certainty": "open"}, token="test")
    worker = SimpleNamespace(home=tmp_path, service_token="test")
    delivery = StrictDelivery(worker, {"turn_id": "turn", "text": "Create result"})
    changes = [{"entry": term, "action": "requires_confirmation", "reason": "Additional context",
                "proposed_content": term["title"] + " revised"} for term in terms]
    auto_change = {"entry": automatic, "action": "automatic", "reason": "Broader context",
                   "proposed_content": "Third revised"}
    with delivery._connect() as db, db:
        delivery._initialize(db)
        db.execute("INSERT INTO strict_delivery_candidates VALUES(?,?,?,?,?,?,?,?,?)",
                   ("candidate", "turn", "", None, b"Deliverable", "text/plain", "digest", "requires_confirmation", "[]"))
        db.execute("INSERT INTO strict_delivery_audits VALUES(?,?,?)",
                   ("candidate", "{}", json.dumps({"decision": "requires_confirmation", "changes": [*changes, changes[0], auto_change]})))

    first, second = delivery.update_previews(library)
    assert first["proposed_content"] == "First revised"
    assert first["deliverable"] == "Deliverable"
    assert delivery.decide_update(library, first, "approve") == "requires_confirmation"
    assert library.view(terms[0]["card_id"], token="test")["content"] == "Original"
    assert library.view(automatic["card_id"], token="test")["content"] == "Original"
    if outcome == "decline":
        assert delivery.decide_update(library, second, "decline") == "rebuild"
        assert delivery.rebuild_context("candidate")["goal"] == "Create result"
        assert delivery.declined_candidates() == [{"candidate_id": "candidate", "entry_id": second["entry_id"]}]
        assert not delivery.update_previews(library)
        assert all(library.view(term["card_id"], token="test")["content"] == "Original" for term in [*terms, automatic])
        assert delivery.executed_updates() == []
        return
    if outcome == "refresh":
        service.update({"schema_version": 1, "operation_id": "external", "card_id": terms[1]["card_id"],
                        "expected_version": 1, "content": "User edit", "certainty": "definite"}, token="test")
        _, refreshed = delivery.update_previews(library)
        assert refreshed["original"] == "User edit"
        assert refreshed["version"] == 2
        assert refreshed["proposed_content"] is None
        assert delivery.decide_update(library, second, "approve") == "reassess"
        assert not delivery.update_previews(library)
        assert delivery.refreshed_candidates() == ["candidate"]
        assert library.view(terms[1]["card_id"], token="test")["content"] == "User edit"
        assert delivery.executed_updates() == []
        return
    assert delivery.decide_update(library, second, "approve") == "approved"
    assert not delivery.update_previews(library)
    for term in [*terms, automatic]:
        assert library.view(term["card_id"], token="test")["content"] == term["title"] + " revised"
    records = delivery.executed_updates()
    assert len(records) == 3
    assert [record["action"] for record in records] == ["requires_confirmation", "requires_confirmation", "automatic"]
    assert records[1]["original"] == "Original"
    assert records[2]["updated"] == "Third revised"
    assert delivery.decide_update(library, second, "approve") == "approved"
    assert delivery.executed_updates() == records
    assert library.view(automatic["card_id"], token="test")["version"] == 2


@pytest.mark.parametrize("stale", [False, True])
def test_open_deviation_updates_once_and_records_same_delivery_on_restart(tmp_path, monkeypatch, stale):
    import json
    from types import SimpleNamespace

    from hostrun.agent_service import AgentService
    from hostrun.desktop_services import strict_delivery
    from hostrun.desktop_services.desktop_worker import DesktopWorker
    from library.pedia.knowledge_cards import KnowledgeCardService

    token = "test"
    agent = AgentService(tmp_path, token=token)
    cards = KnowledgeCardService(tmp_path, token=token)
    term = cards.create({"schema_version": 1, "operation_id": "term", "title": "Term",
                         "content": "Original meaning", "certainty": "open"}, token=token)
    turn = agent.begin_turn({"schema_version": 1, "operation_id": "turn", "expected_version": 1,
                             "draft": True, "precision": "strict", "text": "Show result"}, token=token)
    worker = SimpleNamespace(home=tmp_path, task_id=turn["task_id"], service=agent, service_token=token,
                             library_locations=None)

    def finish(kind, text, fields, candidate):
        child = agent.start_child({"schema_version": 1, "operation_id": kind, "task_id": turn["task_id"],
                                   "input_version": turn["input_version"], "role": "char-executor",
                                   "input_text": json.dumps({"prompt": kind, **fields})}, token=token)
        return agent.finish_child({"schema_version": 1, "operation_id": kind + ":finish", "status": "succeeded",
                                   "expected_version": child["version"], "child_id": child["child_id"],
                                   "result": text, "candidate": candidate}, token=token)

    def check(worker, request):
        return {"findings": [{"item_id": term["card_id"], "quote": "Delivered exactly.",
                              "reason": "An additional case"}] if request["direction"] == "term" else []}

    monkeypatch.setattr(strict_delivery, "_check", check)
    delivery = strict_delivery.StrictDelivery(worker, turn)
    candidate = finish("write", "Delivered exactly.", {}, True)
    candidate_id = candidate["child_id"]
    delivery.stage(candidate)
    delivery.review(candidate_id)
    delivery.audit_context(candidate_id)
    if stale:
        cards.update({"schema_version": 1, "operation_id": "user-change", "card_id": term["card_id"],
                      "expected_version": term["version"], "content": "User changed it", "certainty": "definite"}, token=token)
    verification = {"checks": [{"index": 0, "classification": "biased", "reason": "An additional case",
                                "proposed_content": "Broader meaning"}]}
    verifier = finish("audit", json.dumps(verification), {"verifies": candidate_id}, False)
    reopened = strict_delivery.StrictDelivery(worker, turn)
    if stale:
        with pytest.raises(ReviewRequired, match="核查期间百科已变化"):
            delivery.record_audit(candidate_id, verifier)
        assert reopened.refreshed_candidates() == [candidate_id]
        assert reopened.executed_updates() == []
        assert cards.view(term["card_id"], token=token)["content"] == "User changed it"
        with pytest.raises(ReviewRequired):
            reopened.result("An obsolete version")
        reopened.review(candidate_id)
        _, prior = reopened.audit_context(candidate_id)
        assert prior is None
        new_verifier = finish("new-audit", json.dumps(verification), {"verifies": candidate_id}, False)
        assert reopened.record_audit(candidate_id, new_verifier)["decision"] == "rebuild"
        assert cards.view(term["card_id"], token=token)["content"] == "User changed it"
        return
    audit = delivery.record_audit(candidate_id, verifier)
    assert reopened.record_audit(candidate_id, verifier) == audit
    current = cards.view(term["card_id"], token=token)
    assert current["version"] == term["version"] + 1
    assert audit["decision"] == "approved"
    assert current["content"] == "Broader meaning"
    records = reopened.executed_updates()
    assert [record["original"] for record in records] == ["Original meaning"]
    with pytest.raises(ReviewRequired, match="必须交付同一版本"):
        reopened.rebuild_context(candidate_id)
    output = reopened.result("An obsolete version")
    assert output == "Delivered exactly."
    DesktopWorker._commit_result(worker, turn, output, pedia_updates=records)
    DesktopWorker._commit_result(worker, turn, output, pedia_updates=records)
    messages = AgentService(tmp_path, token=token).read_task(turn["task_id"], token=token)["messages"]
    assert len(messages) == 2
    assert messages[-1]["text"] == "Delivered exactly."
    assert messages[-1]["pedia_updates"] == records


def test_new_term_suggestions_follow_released_candidate_and_refresh_before_decision(tmp_path):
    import json
    from types import SimpleNamespace

    from hostrun.domain_operations import _DesktopOperations
    from hostrun.desktop_services.strict_delivery import StrictDelivery
    from hostrun.desktop_services.pedia_suggestions import list_suggestions, decide_suggestion
    from library.pedia.knowledge_cards import KnowledgeCardService

    cards = KnowledgeCardService(tmp_path, token="test")
    library = _DesktopOperations(cards, token="test").library
    worker = SimpleNamespace(home=tmp_path, service_token="test")
    turn = {"turn_id": "turn", "status": "completed"}
    delivery = StrictDelivery(worker, turn)
    omissions = [{"finding": {"term": name, "quote": f"The candidate discusses {name}."},
                  "reason": "Unlisted term", "proposed_content": f"Definition of {name}."}
                 for name in ("Wavefront", "Aperture", "Doppler")]
    with delivery._connect() as db, db:
        delivery._initialize(db)
        db.execute("INSERT INTO strict_delivery_candidates VALUES(?,?,?,?,?,?,?,?,?)",
                   ("candidate", "turn", "", None, b"Deliverable", "text/plain", "digest", "approved", "[]"))
        db.execute("INSERT INTO strict_delivery_audits VALUES(?,?,?)",
                   ("candidate", "{}", json.dumps({"decision": "approved", "omissions": omissions})))

    assert list_suggestions(library, [{**turn, "status": "running"}]) == []
    wavefront, aperture, doppler = list_suggestions(library, [turn])
    assert all(card["certainty"] == "open" for card in (wavefront, aperture, doppler))
    assert decide_suggestion(library, turn, wavefront, "approve", token="test") == "approved"
    assert decide_suggestion(library, turn, wavefront, "approve", token="test") == "approved"
    entries = {entry["title"]:entry for entry in cards.list(token="test")}
    assert entries["Wavefront"]["certainty"] == "open"
    assert decide_suggestion(library, turn, aperture, "skip", token="test") == "skipped"

    existing = cards.create({"schema_version": 1, "operation_id": "external",
                             "title": "Doppler", "content": "User definition"}, token="test")
    assert decide_suggestion(library, turn, doppler, "approve", token="test") == "refreshed"
    refreshed = list_suggestions(library, [turn])[-1]
    assert refreshed["original"] == "User definition"
    assert refreshed["existing_id"] == existing["card_id"]
    assert decide_suggestion(library, turn, refreshed, "approve", token="test") == "approved"
    assert cards.view(existing["card_id"], token="test")["content"] == "User definition"
    assert {entry["title"] for entry in cards.list(token="test")} == {"Wavefront", "Doppler"}


def test_stage_waits_for_confirmation_of_explicit_mixed_task_pedia_edit(tmp_path):
    from types import SimpleNamespace
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.strict_delivery import StrictDelivery
    from hostrun.domain_operations import _DesktopOperations
    from library.pedia.knowledge_cards import KnowledgeCardService

    token = "test"
    agent = AgentService(tmp_path, token=token)
    turn = agent.begin_turn({"schema_version":1, "operation_id":"turn", "expected_version":1,
                             "draft":True, "precision":"strict", "text":"Edit Pedia then create work"}, token=token)
    worker = SimpleNamespace(home=tmp_path, task_id=turn["task_id"], service=agent, service_token=token,
                             library_locations=None)
    librarian = _DesktopOperations(KnowledgeCardService(tmp_path, token=token), token=token)
    origin = "agent:" + turn["task_id"]
    librarian.request("create", {"schema_version":1, "operation_id":"edit", "title":"A", "content":"User edit"},
                      token=token, origin=origin)
    delivery = StrictDelivery(worker, turn)
    candidate = {"child_id":"candidate", "role":"char-executor", "status":"succeeded", "candidate":True,
                 "result":"Candidate", "input_text":"Write"}
    with pytest.raises(ReviewRequired, match="先确认本任务的百科编辑"):
        delivery.stage(candidate)
    librarian.decide("edit", "confirm", token=token, origin=origin)
    assert delivery.stage(candidate)["term_review_required"]
def test_suggestion_approval_uses_selected_active_pedia(tmp_path):
    import json
    from types import SimpleNamespace

    import pytest
    from hostrun.agent_service import CommandError
    from hostrun.desktop_services.pedia_suggestions import decide_suggestion, list_suggestions
    from hostrun.desktop_services.strict_delivery import StrictDelivery
    from hostrun.domain_operations import _DesktopOperations
    from library.locations import PediaLocations
    from library.pedia.knowledge_cards import KnowledgeCardService

    home = tmp_path / "data"
    workspace = str(tmp_path / "workspace")
    locations = PediaLocations(tmp_path / "project", home)
    locations.current("archive")
    alpha = locations.create_pedia("Alpha", str(tmp_path / "alpha"), "private")
    beta = locations.create_pedia("Beta", str(tmp_path / "beta"), "private")
    cards = KnowledgeCardService(home, token="test", locations=locations)
    library = _DesktopOperations(cards, token="test", locations=locations).library
    turn = {"turn_id": "turn", "status": "completed"}
    delivery = StrictDelivery(SimpleNamespace(home=home, service_token="test"), turn)
    result = {"omissions": [{"finding": {"term": "Wavefront", "quote": "Wavefront"},
                             "reason": "Unlisted", "proposed_content": "Definition"}]}
    with delivery._connect() as db, db:
        delivery._initialize(db)
        db.execute("INSERT INTO strict_delivery_candidates VALUES(?,?,?,?,?,?,?,?,?)",
                   ("candidate", "turn", "", None, b"Deliverable", "text/plain", "digest", "approved", "[]"))
        db.execute("INSERT INTO strict_delivery_audits VALUES(?,?,?)", ("candidate", "{}", json.dumps(result)))

    [preview] = list_suggestions(library, [turn], workspace=workspace)
    assert preview["targets"] == []
    with pytest.raises(CommandError, match="先激活"):
        decide_suggestion(library, turn, preview, "approve", token="test", workspace=workspace)
    locations.set_pedia_active(workspace, alpha["identity"], True)
    [preview] = list_suggestions(library, [turn], workspace=workspace)
    assert [target["identity"] for target in preview["targets"]] == [alpha["identity"]]
    locations.set_pedia_active(workspace, beta["identity"], True)
    [preview] = list_suggestions(library, [turn], workspace=workspace)
    with pytest.raises(CommandError, match="选择"):
        decide_suggestion(library, turn, preview, "approve", token="test", workspace=workspace)
    target = next(target for target in preview["targets"] if target["identity"] == alpha["identity"])
    selection = {**preview, "pedia_identity": alpha["identity"], "revision": target["revision"]}
    assert decide_suggestion(library, turn, selection, "approve", token="test", workspace=workspace) == "approved"
    assert cards.list(token="test") == []
    with locations.read_pedia(alpha["identity"]):
        assert [card["title"] for card in library.list(token="test")] == ["Wavefront"]
