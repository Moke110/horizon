import json

import pytest

from hostrun.agent_service import CommandError
from hostrun.cli import main
from hostrun.librarian import Librarian
from library.locations import LibraryLocations, PediaLocations
from library.pedia.knowledge_cards import KnowledgeCardService


def test_pedia_library_is_independent_and_selection_persists(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("HORIZON_HOME", str(tmp_path / "desktop"))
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

    def unavailable_registry(_):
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

    reopened.provision_workspace(workspace, identities, register=lambda _: None, **arguments)
    reloaded = PediaLocations(tmp_path, home)
    active = reloaded.active_pedias(workspace)
    assert active[:2] == [first, second]
    assert active[2]["name"] == "Testing desk"
    assert active[2]["path"] == str(new_pedia_dir)
    assert reloaded.active_pedias("legacy") == [first]

def test_interrupted_workspace_registration_hides_pending_scope_and_allows_retry(tmp_path):
    class Interrupted(BaseException):
        pass

    home = tmp_path / "profile"
    locations = PediaLocations(tmp_path, home)
    existing = locations.create_pedia("Existing", str(tmp_path / "existing"), "private")
    workspace = str(tmp_path / "work")
    path = tmp_path / "new-pedia"

    def interrupted(_):
        raise Interrupted

    args = {"name": "Workspace", "pedia_path": str(path)}
    with pytest.raises(Interrupted):
        locations.provision_workspace(workspace, [existing["identity"]], register=interrupted, **args)

    reopened = PediaLocations(tmp_path, home)
    assert reopened.catalog() == [existing]
    assert reopened.active_pedias(workspace) == []
    assert not list(path.iterdir())
    reopened.provision_workspace(workspace, [existing["identity"]], register=lambda _: None, **args)
    assert [item["name"] for item in reopened.active_pedias(workspace)] == ["Existing", "Workspace"]

def test_workspace_recovery_masks_pending_scope_while_catalog_is_locked(tmp_path, monkeypatch):
    from library import locations as locations_module

    home = tmp_path / "profile"
    locations = PediaLocations(tmp_path, home)
    existing = locations.create_pedia("Existing", str(tmp_path / "existing"), "private")
    workspace = str(tmp_path / "workspace")
    path = tmp_path / "new-pedia"
    locked = False
    original_write = locations_module.write_json

    def write(file, content):
        if locked and file == home / "pedia-catalog.json":
            raise PermissionError("catalog is locked")
        original_write(file, content)

    def register(_):
        nonlocal locked
        locked = True
        raise PermissionError("registry is locked")

    monkeypatch.setattr(locations_module, "write_json", write)
    args = {"name": "Workspace", "pedia_path": str(path)}
    with pytest.raises(PermissionError, match="registry is locked"):
        locations.provision_workspace(workspace, [existing["identity"]], register=register, **args)

    reopened = PediaLocations(tmp_path, home)
    assert reopened.catalog() == [existing]
    assert reopened.active_pedias(workspace) == []
    assert (path / "library.sqlite3").is_file()
    locked = False
    reopened.provision_workspace(workspace, [existing["identity"]], register=lambda _: None, **args)
    assert [item["name"] for item in reopened.active_pedias(workspace)] == ["Existing", "Workspace"]

def test_workspace_recovery_keeps_committed_registration(tmp_path):
    from common import write_json

    class Interrupted(BaseException):
        pass

    home = tmp_path / "profile"
    locations = PediaLocations(tmp_path, home)
    workspace = str(tmp_path / "workspace")
    path = tmp_path / "new-pedia"

    def registered_then_interrupted(token):
        write_json(home / "workspaces.json", {
            "active": workspace, "views": {workspace: None},
            "names": {workspace: "Workspace"}, "provision_token": token,
        })
        raise Interrupted

    with pytest.raises(Interrupted):
        locations.provision_workspace(workspace, [], name="Workspace", pedia_path=str(path),
                                      register=registered_then_interrupted)

    reopened = PediaLocations(tmp_path, home)
    item, = reopened.catalog()
    assert item["name"] == "Workspace"
    assert reopened.active_pedias(workspace) == [item]
    assert (path / "library.sqlite3").is_file()

@pytest.mark.parametrize("foreign", [False, True])
def test_workspace_recovery_preserves_unverified_database(tmp_path, foreign):
    from contextlib import closing
    import shutil
    import sqlite3

    class Interrupted(BaseException):
        pass

    home = tmp_path / "profile"
    locations = PediaLocations(tmp_path, home)
    path = tmp_path / "new-pedia"
    workspace = str(tmp_path / "workspace")
    database = path / "library.sqlite3"

    def interrupted(_):
        raise Interrupted

    with pytest.raises(Interrupted):
        locations.provision_workspace(workspace, [], name="Workspace", pedia_path=str(path),
                                      register=interrupted)

    reopened = PediaLocations(tmp_path, home)
    if foreign:
        archive = LibraryLocations(tmp_path / "archive-project").current("archive")
        shutil.copyfile(archive["path"] + "/library.sqlite3", database)
        before = database.read_bytes()
        assert reopened.catalog() == []
        assert database.read_bytes() == before
    else:
        with closing(sqlite3.connect(database)) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            assert reopened.active_pedias(workspace) == []
            assert database.is_file()
        assert reopened.catalog() == []
        assert not database.exists()

def test_managed_pedia_keeps_stable_path_when_renamed(tmp_path):
    home = tmp_path / "app data"
    locations = PediaLocations(tmp_path / "project", home)
    entry = locations.create_pedia("Original", visibility="private")
    assert entry["path"] == str(home / "horizon-knowledge-bases" / entry["identity"])
    assert locations.active_pedias("workspace") == []
    locations.rename_pedia(entry["identity"], "Renamed")
    reopened = PediaLocations(tmp_path / "project", home)
    assert reopened.current("pedia") == {**entry, "name": "Renamed"}

def test_managed_workspace_pedia_rolls_back_and_can_retry(tmp_path):
    home = tmp_path / "app data"
    workspace = str(tmp_path / "workspace")
    locations = PediaLocations(tmp_path / "project", home)
    standalone = locations.create_pedia("Standalone")
    locations.set_pedia_active("other workspace", standalone["identity"], True)

    def unavailable_registry(token):
        raise OSError("registry locked")

    arguments = dict(name="Workspace", create_pedia=True)
    with pytest.raises(OSError, match="registry locked"):
        locations.provision_workspace(workspace, [standalone["identity"]], register=unavailable_registry, **arguments)

    reopened = PediaLocations(tmp_path / "project", home)
    assert reopened.catalog() == [standalone]
    assert reopened.active_pedias(workspace) == []
    assert list((home / "horizon-knowledge-bases").iterdir()) == [home / "horizon-knowledge-bases" / standalone["identity"]]
    reopened.provision_workspace(workspace, [standalone["identity"]], register=lambda _: None, **arguments)
    assert [entry["name"] for entry in reopened.active_pedias(workspace)] == ["Standalone", "Workspace"]
    assert reopened.active_pedias("other workspace") == [standalone]
