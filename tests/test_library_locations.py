import json
from pathlib import Path

import pytest

from hostrun.agent_service import CommandError
from hostrun.cli import main
from hostrun.librarian import Librarian
from library.locations import LibraryLocations
from library.pedia.knowledge_cards import KnowledgeCardService


def test_archive_location_cli_initializes_project_library_without_legacy_fallback(tmp_path, capsys):
    project = tmp_path / "project"
    project.mkdir()
    old_archive = tmp_path / "horizon-archive"
    old_archive.mkdir()
    (old_archive / "untouched.txt").write_text("legacy", encoding="utf-8")

    assert main(["--code", str(project), "library-location", "archive"]) == 0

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
    legacy = Librarian(cards, token=token)
    legacy.request_document_file(
        original, {"operation_id": "old", "title": "Old", "summary": "Legacy source"}, token=token, origin="gui",
    )
    legacy.decide("old", "confirm", token=token, origin="gui")
    library = Librarian(cards, token=token, locations=locations)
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

