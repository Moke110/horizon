"""Focused public-behavior tests for K1: local Frontier drives real retrieval.

The seam under test is FrontierService (public application service) ->
KnowledgeScopeProvider -> VoyagerService, persisted in the stable data home.
Tests exercise positive, failure, replay/concurrency and persistence behavior;
they do not reach any live source or cloud Base.
"""

import re
import threading

import pytest

from hostrun.agent_service import CommandError
from hostrun.frontier import FrontierService
from hostrun.knowledge_cards import KnowledgeCardService
from hostrun.librarian import Librarian


def frontier_command(**overrides):
    command = {
        "schema_version": 1,
        "operation_id": "create-1",
        "question": "可解释人工智能如何用于单细胞扰动预测？",
        "status": "following",
        "scope": {
            "text": "可解释人工智能",
            "alternatives": ["explainable artificial intelligence"],
            "sources": ["arxiv"],
        },
        "hard_constraints": {"must_include": ["解释"], "exclude": ["广告"]},
        "relations": [],
    }
    command.update(overrides)
    return command


def window(**overrides):
    result = {"mode": "initial", "basis": "discovered",
              "from_at": 100, "until_at": 200, "overlap_seconds": 10}
    result.update(overrides)
    return result




def test_create_frontier_persists_question_scope_status_and_empty_relations(tmp_path):
    service = FrontierService(tmp_path, token="s")
    created = service.create(frontier_command(), token="s")
    assert re.fullmatch(r"f-[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}", created["frontier_id"])
    assert created["version"] == 1
    assert created["question"] == "可解释人工智能如何用于单细胞扰动预测？"
    assert created["status"] == "following"
    assert created["relations"] == []
    assert created["scope"]["text"] == "可解释人工智能"
    assert created["scope"]["sources"] == ["arxiv"]
    assert created["hard_constraints"] == {"must_include": ["解释"], "exclude": ["广告"]}
    assert service.view(created["frontier_id"], token="s") == created
    # Persistence across a fresh service on the same home.
    reopened = FrontierService(tmp_path, token="s")
    assert reopened.view(created["frontier_id"], token="s") == created








def test_version_conflict_and_terminal_guard_on_update(tmp_path):
    service = FrontierService(tmp_path, token="s")
    frontier = service.create(frontier_command(), token="s")
    with pytest.raises(CommandError) as exc:
        service.update({"schema_version": 1, "operation_id": "bad-1",
                        "frontier_id": frontier["frontier_id"],
                        "expected_version": 99, "status": "resolved"}, token="s")
    assert exc.value.code == "version_conflict"

    service.delete({"schema_version": 1, "operation_id": "delete-2",
                    "frontier_id": frontier["frontier_id"],
                    "expected_version": frontier["version"]}, token="s")
    with pytest.raises(CommandError) as exc:
        service.update({"schema_version": 1, "operation_id": "edit-deleted",
                        "frontier_id": frontier["frontier_id"],
                        "expected_version": 2, "status": "following"}, token="s")
    assert exc.value.code == "invalid_transition"




def test_replay_same_operation_returns_same_frontier_and_rejects_conflict(tmp_path):
    service = FrontierService(tmp_path, token="s")
    created = service.create(frontier_command(), token="s")
    assert service.create(frontier_command(), token="s") == created
    with pytest.raises(CommandError) as exc:
        service.create(frontier_command(question="另一个问题"), token="s")
    assert exc.value.code == "operation_conflict"


def test_concurrent_create_with_same_operation_id_is_idempotent(tmp_path):
    service = FrontierService(tmp_path, token="s")
    results = []

    def run():
        results.append(service.create(frontier_command(), token="s")["frontier_id"])

    threads = [threading.Thread(target=run) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert len(results) == 4
    assert len(set(results)) == 1
    assert len(service.list(token="s")) == 1


def test_invalid_scope_and_status_are_rejected(tmp_path):
    service = FrontierService(tmp_path, token="s")
    with pytest.raises(CommandError) as exc:
        service.create(frontier_command(scope={"text": "主题", "alternatives": [], "sources": []}), token="s")
    assert exc.value.code == "invalid_scope"
    with pytest.raises(CommandError) as exc:
        service.create(frontier_command(status="weird"), token="s")
    assert exc.value.code == "invalid_status"


def test_desktop_frontier_commands_route_through_public_seam(tmp_path):
    from hostrun.desktop_bridge import frontier_command as bridge

    librarian = Librarian(KnowledgeCardService(tmp_path, token="s"), token="s")
    kind, pending = bridge(librarian, {"action": "frontier_create", **frontier_command()}, token="s")
    assert kind == "frontier_confirmation" and pending["status"] == "pending"
    assert librarian.list_frontiers(token="s") == []
    _, result = bridge(librarian, {"action": "frontier_confirm", "operation_id": pending["operation_id"],
                                  "choice": "confirm"}, token="s")
    created = result["results"][0]
    assert created["status"] == "following"
    kind, view = bridge(librarian, {"action": "frontier_open",
                                  "frontier_id": created["frontier_id"]}, token="s")
    assert kind == "frontier_view" and view == created
    kind, view = bridge(librarian, {"action": "frontier_open",
                                  "frontier_id": created["frontier_id"],
                                  "operation_id": "open-frontier"}, token="s")
    assert kind == "frontier_view"
    assert view == {**created, "read_operation_id": "open-frontier"}
    kind, listed = bridge(librarian, {"action": "frontier_list"}, token="s")
    assert kind == "frontier_list" and listed[0]["frontier_id"] == created["frontier_id"]
    with pytest.raises(CommandError):
        bridge(librarian, {"action": "frontier_unknown"}, token="s")




def test_desktop_replayed_update_returns_its_original_committed_view(tmp_path):
    from hostrun.desktop_bridge import frontier_command as bridge

    librarian = Librarian(KnowledgeCardService(tmp_path, token="s"), token="s")

    def apply(command):
        kind, pending = bridge(librarian, command, token="s")
        assert kind == "frontier_confirmation"
        _, result = bridge(librarian, {"action": "frontier_confirm", "operation_id": pending["operation_id"],
                                      "choice": "confirm"}, token="s")
        return result["results"][0]

    created = apply({"action": "frontier_create", **frontier_command()})
    pause = {"action": "frontier_update", "schema_version": 1, "operation_id": "upd-pause",
             "frontier_id": created["frontier_id"], "expected_version": created["version"],
             "status": "paused"}
    paused = apply(pause)
    assert (paused["version"], paused["status"], paused["operation_id"]) == (2, "paused", "upd-pause")

    follow = {"action": "frontier_update", "schema_version": 1, "operation_id": "upd-follow",
              "frontier_id": created["frontier_id"], "expected_version": paused["version"],
              "status": "following"}
    followed = apply(follow)
    assert followed["version"] == 3 and followed["status"] == "following"

    assert apply(pause) == paused
    assert librarian.view_frontier(created["frontier_id"], token="s") == followed


def test_resolve_scope_is_the_public_knowledge_provider_entry(tmp_path):
    service = FrontierService(tmp_path, token="s")
    frontier = service.create(frontier_command(), token="s")
    scope = service.resolve_scope(frontier["frontier_id"], token="s")
    assert scope == {
        "kind": "frontier",
        "frontier_id": frontier["frontier_id"],
        "frontier_version": 1,
        "text": "可解释人工智能",
        "alternatives": ["explainable artificial intelligence"],
        "must_include": ["解释"],
        "exclude": ["广告"],
        "sources": ["arxiv"],
    }
    paused = service.update({"schema_version": 1, "operation_id": "pause-2",
                             "frontier_id": frontier["frontier_id"],
                             "expected_version": 1, "status": "paused"}, token="s")
    with pytest.raises(CommandError) as exc:
        service.resolve_scope(paused["frontier_id"], token="s")
    assert exc.value.code == "frontier_inactive"
