import json
from pathlib import Path

import pytest

from hostrun.agent_service import CommandError
from hostrun.cli import main
from tests.support.domain_fixture import DomainFixture
from library.locations import LibraryLocations
from library.pedia.knowledge_cards import KnowledgeCardService


def test_archive_location_cli_initializes_project_library_without_legacy_fallback(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("HORIZON_HOME", str(tmp_path / "desktop"))
    project = tmp_path / "project"
    project.mkdir()
    old_archive = tmp_path / "horizon-archive"
    old_archive.mkdir()
    (old_archive / "untouched.txt").write_text("legacy", encoding="utf-8")

    assert main(["--code", str(project), "archive-location"]) == 0

    result = json.loads(capsys.readouterr().out)
    archive = project / "horizon-library" / "archive"
    assert result["path"] == str(archive)
    assert (archive / "library.sqlite3").is_file()
    assert sorted(path.name for path in old_archive.iterdir()) == ["untouched.txt"]

def test_running_archive_switches_its_records_and_originals(tmp_path):
    project = tmp_path / "project"
    desktop = tmp_path / "desktop"
    original = tmp_path / "document.html"
    original.write_bytes(b"<p>Original</p>")
    token = "desktop"
    locations = LibraryLocations(project)
    initial = locations.current("archive")
    cards = KnowledgeCardService(desktop, token=token)
    legacy = DomainFixture(cards, token=token)
    legacy.request_document_file(
        original, {"operation_id": "old", "title": "Old", "summary": "Legacy source"}, token=token, origin="gui",
    )
    legacy.decide("old", "confirm", token=token, origin="gui")
    library = DomainFixture(cards, token=token, locations=locations)
    assert library.list_sources(token=token) == []

    library.request_document_file(
        original, {"operation_id": "new", "title": "New", "summary": "Selected source"}, token=token, origin="gui",
    )
    def occupied():
        return library.archive_occupied(token=token)

    alternate = project / "other-archive"
    with pytest.raises(CommandError, match="任务结束"):
        locations.select("archive", str(alternate), occupied=occupied)
    assert not alternate.exists()
    document = library.decide("new", "confirm", token=token, origin="gui")["results"][0]
    assert document["source_id"] != legacy.list_sources(token=token)[0]["source_id"]
    assert (Path(initial["path"]) / "originals" / "documents" / f"{document['source_id']}.html").read_bytes() == original.read_bytes()

    selected = locations.select("archive", str(alternate), occupied=occupied)
    assert selected["identity"] != initial["identity"]
    assert library.list_sources(token=token) == []
    reopened = LibraryLocations(project)
    assert reopened.current("archive") == selected
    reopened.select("archive", initial["path"], occupied=occupied)
    assert library.open_source(document["source_id"], token=token)["available"]

    invalid = project / "invalid"
    invalid.mkdir()
    (invalid / "unrelated.txt").write_text("leave alone", encoding="utf-8")
    for target in (invalid, project.parent, project / "horizon-library", Path(initial["path"]) / "nested"):
        with pytest.raises(CommandError):
            reopened.select("archive", str(target), occupied=occupied)
        assert reopened.current("archive") == initial
    assert list(invalid.iterdir()) == [invalid / "unrelated.txt"]


def test_retired_writing_reference_location_preserves_files(tmp_path):
    project = tmp_path / "project"
    legacy = project / "horizon-library" / "writer-reference"
    legacy.mkdir(parents=True)
    original = legacy / "original.html"
    original.write_bytes(b"<p>Historical example</p>")

    locations = LibraryLocations(project)
    locations.settings.parent.mkdir(parents=True, exist_ok=True)
    locations.settings.write_text(json.dumps({"writer-reference": str(legacy)}), encoding="utf-8")
    assert locations.current("archive")["kind"] == "archive"
    with pytest.raises(SystemExit):
        main(["--code", str(project), "library-location", "writer-reference"])
    assert original.read_bytes() == b"<p>Historical example</p>"


@pytest.mark.parametrize(("kind", "missing_table"), [
    ("archive", "library_report_drafts"),
    ("pedia", "knowledge_card_operations"),
])
def test_incomplete_library_does_not_replace_current_location(tmp_path, kind, missing_table):
    import sqlite3

    locations = LibraryLocations(tmp_path)
    initial = locations.current(kind)
    alternate = tmp_path / "alternate"
    locations.select(kind, str(alternate), occupied=lambda: False)
    locations.select(kind, initial["path"], occupied=lambda: False)
    with sqlite3.connect(alternate / "library.sqlite3") as db:
        db.execute(f"DROP TABLE {missing_table}")
    before = (alternate / "library.sqlite3").read_bytes()
    with pytest.raises(CommandError):
        locations.select(kind, str(alternate), occupied=lambda: False)
    assert locations.current(kind) == initial
    assert (alternate / "library.sqlite3").read_bytes() == before


def test_pre_split_confirmation_is_not_visible_or_actionable_in_new_library(tmp_path):
    token = "desktop"
    cards = KnowledgeCardService(tmp_path / "desktop", token=token)
    legacy = DomainFixture(cards, token=token)
    original = tmp_path / "original.html"
    original.write_text("<p>Legacy</p>", encoding="utf-8")
    fields = {"operation_id": "same", "title": "Legacy", "summary": "Summary"}
    legacy.request_document_file(original, fields, token=token, origin="gui")

    locations = LibraryLocations(tmp_path / "project")
    locations.current("archive")
    library = DomainFixture(cards, token=token, locations=locations)
    assert not library.archive_occupied(token=token)
    assert library.confirmations(token=token, origin="gui") == []
    with pytest.raises(CommandError):
        library.decide("same", "confirm", token=token, origin="gui")
    library.request_document_file(original, {**fields, "title": "Current"}, token=token, origin="gui")
    library.decide("same", "confirm", token=token, origin="gui")
    assert legacy.confirmations(token=token, origin="gui")[0]["status"] == "pending"
    assert library.list_sources(token=token)[0]["title"] == "Current"

    initial = locations.current("archive")
    locations.select("archive", str(tmp_path / "project" / "other"), occupied=lambda: False)
    assert library.confirmations(token=token, origin="gui") == []
    locations.select("archive", initial["path"], occupied=lambda: False)
    assert library.confirmations(token=token, origin="gui")[0]["status"] == "confirmed"


def test_legacy_location_command_is_retired():
    with pytest.raises(SystemExit):
        main(["library-location", "archive"])


def test_cross_volume_archive_creation_and_reopen(tmp_path, monkeypatch):
    import errno
    import os

    settings = tmp_path / "profile-volume" / "app"
    project = tmp_path / "data-volume" / "project"
    rename = os.rename

    def same_volume_rename(source, target):
        if Path(source).is_relative_to(settings) and Path(target).is_relative_to(project):
            raise OSError(errno.EXDEV, "cross-device rename")
        return rename(source, target)

    monkeypatch.setattr(os, "rename", same_volume_rename)
    opened = LibraryLocations(project, settings_home=settings).current("archive")
    assert Path(opened["path"]) == project / "horizon-library" / "archive"
    assert LibraryLocations(project, settings_home=settings).current("archive") == opened

def test_moving_archive_preserves_managed_document_path_and_preview(tmp_path):
    project = tmp_path / "project"
    locations = LibraryLocations(project)
    initial = Path(locations.current("archive")["path"])
    token = "desktop"
    library = DomainFixture(KnowledgeCardService(tmp_path / "home", token=token), token=token, locations=locations)
    original = tmp_path / "selected.html"
    original.write_bytes(b"<p>Selected</p>")
    library.request_document_file(original, dict(operation_id="register", title="Selected", summary="Archive", judgment="trusted"),
                                  token=token, origin="gui")
    document, = library.decide("register", "confirm", token=token, origin="gui")["results"]
    reference = document["horizon_id"]
    moved = initial.rename(project / "relocated")
    original.unlink()
    locations.select("archive", str(moved), occupied=lambda: False)
    entry, = library.list_sources(token=token)
    assert not entry["file_missing"]
    expected_path = moved / Path(document["file_path"]).relative_to(initial)
    assert Path(entry["file_path"]) == expected_path
    package, content = library.source_original(reference, token=token)
    assert Path(package["document"]["file_path"]) == expected_path
    assert content == b"<p>Selected</p>"
