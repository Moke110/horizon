import json

import pytest

from hostrun.agent_service import CommandError
from hostrun.cli import main
from hostrun.librarian import Librarian
from library.locations import LibraryLocations
from library.pedia.knowledge_cards import KnowledgeCardService


def test_pedia_library_is_independent_and_selection_persists(tmp_path, capsys):
    project = tmp_path / "project"
    desktop = tmp_path / "desktop"
    token = "desktop"
    locations = LibraryLocations(project)
    archive = locations.current("archive")
    original = locations.current("pedia")
    legacy = Librarian(KnowledgeCardService(desktop, token=token), token=token)
    legacy.request("create", {"schema_version": 1, "operation_id": "legacy", "title": "Legacy", "content": "Legacy term"}, token=token, origin="gui")
    legacy.decide("legacy", "confirm", token=token, origin="gui")

    owner = Librarian(KnowledgeCardService(desktop, token=token, locations=locations), token=token, locations=locations)
    assert owner.list(token=token) == []
    owner.request("create", {"schema_version": 1, "operation_id": "first", "title": "First", "content": "Selected term"}, token=token, origin="gui")
    with pytest.raises(CommandError, match="任务结束"):
        locations.select("pedia", str(project / "other-pedia"), occupied=lambda: owner.pedia_occupied(token=token))
    term, = owner.decide("first", "confirm", token=token, origin="gui")["results"]
    owner.request_question("create", {
        "schema_version": 1, "operation_id": "question", "prompt": "Question?",
        "answer": f"[[term:{term['card_id']}]]",
    }, token=token, origin="gui")
    owner.decide("question", "confirm", token=token, origin="gui")
    owner.request_frontier("create", {"operation_id": "frontier", "question": "Frontier?"},
                           token=token, origin="gui")
    owner.decide("frontier", "confirm", token=token, origin="gui")
    assert [term["title"] for term in owner.list(token=token)] == ["First"]

    selected = locations.select("pedia", str(project / "other-pedia"), occupied=lambda: False)
    assert owner.list(token=token) == []
    assert owner.list_questions(token=token) == []
    assert owner.list_frontiers(token=token) == []
    assert main(["--code", str(project), "library-location", "pedia"]) == 0
    assert json.loads(capsys.readouterr().out) == selected
    assert LibraryLocations(project).current("pedia") == selected
    locations.select("pedia", original["path"], occupied=lambda: False)
    assert [term["title"] for term in owner.list(token=token)] == ["First"]
    assert [question["prompt"] for question in owner.list_questions(token=token)] == ["Question?"]
    assert [frontier["question"] for frontier in owner.list_frontiers(token=token)] == ["Frontier?"]
    assert [term["title"] for term in legacy.list(token=token)] == ["Legacy"]
    assert locations.current("archive") == archive
