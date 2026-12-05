import json

import pytest

from hostrun.agent_service import CommandError
from hostrun.cli import main
from hostrun.librarian import Librarian
from library.locations import LibraryLocations, PediaLocations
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

def test_workspace_provisioning_rolls_back_new_pedia_if_registry_cannot_be_written(tmp_path):
    home = tmp_path / "profile"
    locations = PediaLocations(tmp_path, home)
    first = locations.create_pedia("First", str(tmp_path / "first"), "private")
    second = locations.create_pedia("Second", str(tmp_path / "second"), "private")
    workspace = str(tmp_path / "work")
    new_pedia_dir = tmp_path / "new-pedia"
    locations.set_pedia_active("legacy", first["identity"], True)

    def unavailable_registry():
        raise PermissionError("registry unavailable")

    arguments = {
        "name": "Testing desk", "pedia_path": str(new_pedia_dir),
    }
    identities = [first["identity"], second["identity"]]
    with pytest.raises(PermissionError, match="registry unavailable"):
        locations.provision_workspace(workspace, identities, register=unavailable_registry, **arguments)

    reopened = PediaLocations(tmp_path, home)
    assert reopened.catalog() == [first, second]
    assert reopened.active_pedias(workspace) == []
    assert reopened.active_pedias("legacy") == [first]
    assert not list(new_pedia_dir.iterdir())

    reopened.provision_workspace(workspace, identities, register=lambda: None, **arguments)
    reloaded = PediaLocations(tmp_path, home)
    active = reloaded.active_pedias(workspace)
    assert active[:2] == [first, second]
    assert active[2]["name"] == "Testing desk"
    assert active[2]["path"] == str(new_pedia_dir)
    assert reloaded.active_pedias("legacy") == [first]
