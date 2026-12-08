from library.locations import PediaLocations


def test_private_pedia_catalog_persists_identity_and_browsing(tmp_path):
    home = tmp_path / "data"
    project = tmp_path / "project"
    locations = PediaLocations(project, home)
    assert locations.catalog() == []
    first = locations.create_pedia("First", str(tmp_path / "first"), "private")
    second = locations.create_pedia("Second", str(tmp_path / "second"), "private")
    assert first["identity"] != second["identity"]
    assert locations.current("pedia")["identity"] == second["identity"]
    reopened = PediaLocations(project, home)
    assert reopened.catalog() == [first, second]
    assert reopened.current("pedia")["identity"] == second["identity"]
    reopened.browse_pedia(first["identity"])
    assert reopened.current("pedia")["path"] == first["path"]


def test_private_pedia_never_attaches_legacy_or_public_location(tmp_path):
    import pytest

    from hostrun.agent_service import CommandError
    from library.locations import LibraryLocations

    project = tmp_path / "project"
    legacy = LibraryLocations(project).current("pedia")
    locations = PediaLocations(project, tmp_path / "data")
    assert locations.current("pedia")["identity"] != legacy["identity"]
    with pytest.raises(CommandError):
        locations.browse_pedia(legacy["identity"])
    with pytest.raises(CommandError):
        locations.create_pedia("Legacy", legacy["path"], "private")
    with pytest.raises(CommandError):
        locations.create_pedia("Public", str(tmp_path / "public"), "public")
    with pytest.raises(CommandError):
        locations.select("pedia", legacy["path"], occupied=lambda: False)
    assert locations.catalog() == []


def test_pedia_writes_remain_in_the_owning_encyclopedia(tmp_path):
    from tests.support.domain_fixture import DomainFixture
    from library.pedia.knowledge_cards import KnowledgeCardService

    home = tmp_path / "data"
    locations = PediaLocations(tmp_path / "project", home)
    locations.current("archive")
    first = locations.create_pedia("First", str(tmp_path / "first"), "private")
    token = "desktop"
    owner = DomainFixture(KnowledgeCardService(home, token=token, locations=locations),
                      token=token, locations=locations)
    owner.request("create", {"schema_version": 1, "operation_id": "first", "title": "First",
                             "content": "First encyclopedia"}, token=token, origin="gui")
    owner.decide("first", "confirm", token=token, origin="gui")
    locations.create_pedia("Second", str(tmp_path / "second"), "private")
    assert owner.list(token=token) == []
    locations.browse_pedia(first["identity"])
    assert [term["title"] for term in owner.list(token=token)] == ["First"]

def test_activation_is_workspace_scoped_persistent_and_independent_of_browsing(tmp_path):
    home = tmp_path / "data"
    project = tmp_path / "project"
    first_workspace = str(tmp_path / "east")
    second_workspace = str(tmp_path / "west")
    locations = PediaLocations(project, home)
    first = locations.create_pedia("Alpha", str(tmp_path / "alpha"), "private")
    assert locations.active_pedias(first_workspace) == []
    locations.set_pedia_active(first_workspace, first["identity"], True)
    second = locations.create_pedia("Beta", str(tmp_path / "beta"), "private")

    reopened = PediaLocations(project, home)
    assert reopened.current("pedia") == second
    assert reopened.active_pedias(first_workspace) == [first]
    assert reopened.active_pedias(second_workspace) == []
    reopened.set_pedia_active(first_workspace, first["identity"], False)
    assert locations.active_pedias(first_workspace) == []

def test_unavailable_browse_location_does_not_block_archive_or_resolve_an_explicit_owner(tmp_path):
    import pytest

    from hostrun.agent_service import CommandError

    locations = PediaLocations(tmp_path / "project", tmp_path / "data")
    pedia = locations.create_pedia("Alpha", str(tmp_path / "alpha"), "private")
    archive = locations.current("archive")
    (tmp_path / "alpha").rename(tmp_path / "moved")
    assert locations.current("archive") == archive
    assert locations.current("pedia")["identity"] != pedia["identity"]
    with locations.read_pedia("unknown"), pytest.raises(CommandError, match="原百科条目不可用"):
        locations.current("pedia")
    with locations.read_pedia(pedia["identity"]), pytest.raises(CommandError, match="原百科条目不可用"):
        locations.current("pedia")


def test_delete_pedia_removes_file_and_activations_across_reopen(tmp_path):
    from pathlib import Path
    locations = PediaLocations(tmp_path / "project", tmp_path / "data")
    keep = locations.create_pedia("Keep")
    remove = locations.create_pedia("Remove")
    for workspace in ("east", "west"):
        for item in (keep, remove):
            locations.set_pedia_active(workspace, item["identity"], True)
    locations.delete_pedia(remove["identity"])
    reopened = PediaLocations(tmp_path / "project", tmp_path / "data")
    assert reopened.catalog() == [keep]
    assert reopened.current("pedia") == keep
    assert not (Path(remove["path"]) / "library.sqlite3").exists()
    for workspace in ("east", "west"):
        assert reopened.active_pedias(workspace) == [keep]
