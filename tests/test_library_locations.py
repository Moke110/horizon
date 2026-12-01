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


def test_writing_reference_switches_documents_and_codes_but_keeps_draft_basis(tmp_path, capsys):
    from hostrun.writing_basis import WritingBasis
    from library.writer_reference.writer_reference import list_codes, list_examples

    home = tmp_path / "desktop"
    project = tmp_path / "project"
    token = "desktop"
    cards = KnowledgeCardService(home, token=token)
    legacy = Librarian(cards, token=token)
    fields = {"title": "Example", "summary": "Summary", "html": "<p>Example</p>"}
    legacy.change_reference("save_doc", "legacy", {**fields, "title": "Legacy"}, token=token)

    locations = LibraryLocations(project)
    archive = locations.current("archive")
    initial = locations.current("writer-reference")
    assert Path(initial["path"]) == project / "horizon-library" / "writer-reference"
    librarian = Librarian(cards, token=token, locations=locations)
    assert list_examples(home, locations=locations) == []

    doc = librarian.change_reference("save_doc", "example", fields, token=token)
    code = librarian.change_reference("save_code", "code", {"text": "Keep citations"}, token=token)
    basis = WritingBasis.start(home, {"topic": "Draft"}, locations=locations)
    basis.bind_draft("draft")
    selected = locations.select("writer-reference", str(project / "other"), occupied=lambda: False)
    assert list_examples(home, locations=locations) == []
    assert list_codes(home, locations=locations) == []
    assert LibraryLocations(project).current("writer-reference") == selected
    assert main(["--code", str(project), "library-location", "writer-reference"]) == 0
    assert json.loads(capsys.readouterr().out) == selected
    with pytest.raises(CommandError):
        locations.select("writer-reference", archive["path"], occupied=lambda: False)
    assert locations.current("archive") == archive
    assert locations.current("writer-reference") == selected

    frozen = WritingBasis.for_draft(home, "draft").read({"action": "writing_references"})
    assert frozen["examples"][0]["reference_id"] == doc["reference_id"]
    assert frozen["codes"] == [code]
    locations.select("writer-reference", initial["path"], occupied=lambda: False)
    assert list_examples(home, locations=locations)[0]["reference_id"] == doc["reference_id"]
    assert list_examples(home)[0]["title"] == "Legacy"

@pytest.mark.parametrize(("kind", "missing_table"), [
    ("archive", "library_report_drafts"),
    ("pedia", "knowledge_card_operations"),
    ("writer-reference", "reference_doc_operations"),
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
    legacy = Librarian(cards, token=token)
    original = tmp_path / "original.html"
    original.write_text("<p>Legacy</p>", encoding="utf-8")
    fields = {"operation_id": "same", "title": "Legacy", "summary": "Summary"}
    legacy.request_document_file(original, fields, token=token, origin="gui")

    locations = LibraryLocations(tmp_path / "project")
    locations.current("archive")
    library = Librarian(cards, token=token, locations=locations)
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
