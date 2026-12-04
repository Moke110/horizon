from tests.support.legacy_materials import seed_offline_document
from tests.support.reviewed_draft import review_draft
import hashlib
import os
from pathlib import Path
import re

import pytest

from hostrun.agent_service import CommandError
from library.pedia.knowledge_cards import KnowledgeCardService
from hostrun.librarian import Librarian
from library.locations import LibraryLocations


TOKEN = "test"
ORIGIN = "agent:report-task"
HTML = "<!doctype html><h1>Finding</h1><p>Confirmed research.</p>"


def librarian(home):
    return Librarian(KnowledgeCardService(home, token=TOKEN), token=TOKEN)


def document(service):
    path = service.library.archive.documents.home / "source.html"
    path.write_bytes(b"<p>Source evidence.</p>")
    service.request_document_file(path, {
        "operation_id": "source", "title": "Source", "summary": "Evidence",
    }, token=TOKEN, origin=ORIGIN)
    result = service.decide("source", "confirm", token=TOKEN, origin=ORIGIN)
    return result["results"][0]["source_id"]


@pytest.mark.parametrize("independent", [False, True])
def test_confirming_completed_report_publishes_one_reopenable_original(tmp_path, independent):
    locations = LibraryLocations(tmp_path) if independent else None
    if locations is not None:
        locations.current("archive")

    def reopen():
        return Librarian(KnowledgeCardService(tmp_path, token=TOKEN), token=TOKEN, locations=locations)

    service = reopen()
    covered = document(service)
    review_draft(tmp_path, HTML, [covered], locations=locations)
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    request = {
        "operation_id": "publish-report", "draft_id": draft["draft_id"],
        "title": "Finding", "summary": "Research overview",
        "covered_docs": [covered],
    }
    card = service.request_report("create", request, token=TOKEN, origin=ORIGIN)
    assert card["status"] == "pending"
    assert reopen().list_reports(token=TOKEN) == []
    assert list(tmp_path.glob("archive/originals/reports/*.html")) == []

    decision = reopen().decide("publish-report", "confirm", token=TOKEN, origin=ORIGIN)
    report, = decision["results"]
    assert decision["status"] == "confirmed"
    assert re.fullmatch(r"r-[0-9a-f]{32}", report["report_id"])
    assert report["status"] == "completed"
    assert report["covered_docs"] == [covered]
    assert report["sha256"] == hashlib.sha256(HTML.encode("utf-8")).hexdigest()
    assert Path(report["file_path"]).read_text(encoding="utf-8") == HTML
    assert reopen().open_report(report["report_id"], token=TOKEN) == {"report": report, "html": HTML}
    assert reopen().open_report(report["horizon_id"], token=TOKEN) == {"report": report, "html": HTML}
    assert reopen().view_source(covered, token=TOKEN)["horizon_id"] != report["horizon_id"]
    assert reopen().decide("publish-report", "confirm", token=TOKEN, origin=ORIGIN) == decision


def test_drafts_and_rejected_reports_do_not_escape_their_task_or_cache(tmp_path):
    service = librarian(tmp_path)
    covered = document(service)
    review_draft(tmp_path, HTML, [covered])
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    request = {
        "operation_id": "interrupted", "draft_id": draft["draft_id"],
        "title": "Finding", "summary": "Research overview", "covered_docs": [covered],
    }
    for ids in ([], ["d-" + "0" * 32]):
        with pytest.raises(CommandError):
            service.request_report("create", {**request, "covered_docs": ids}, token=TOKEN, origin=ORIGIN)
    with pytest.raises(CommandError) as error:
        service.request_report("create", request, token=TOKEN, origin="agent:other")
    assert error.value.code == "report_unavailable"
    service.request_report("create", request, token=TOKEN, origin=ORIGIN)
    with pytest.raises(CommandError, match="本会话没有该确认请求"):
        service.decide("interrupted", "confirm", token=TOKEN, origin="agent:other")
    assert service.decide("interrupted", "reject", token=TOKEN, origin=ORIGIN)["status"] == "rejected"
    assert librarian(tmp_path).list_reports(token=TOKEN) == []
    assert list(tmp_path.glob("archive/originals/reports/*.html")) == []


def test_registered_report_rejects_in_place_changes(tmp_path):
    service = librarian(tmp_path)
    covered = document(service)
    review_draft(tmp_path, HTML, [covered])
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    request = {
        "operation_id": "publish-report", "draft_id": draft["draft_id"],
        "title": "Finding", "summary": "Research overview", "covered_docs": [covered],
    }
    service.request_report("create", request, token=TOKEN, origin=ORIGIN)
    result = service.decide("publish-report", "confirm", token=TOKEN, origin=ORIGIN)
    report, = result["results"]
    with pytest.raises(CommandError) as error:
        service.request_report("update", {
            **request, "report_id": report["report_id"], "title": "Rewritten",
        }, token=TOKEN, origin=ORIGIN)
    assert error.value.code == "immutable_report"
    assert service.open_report(report["report_id"], token=TOKEN) == {"report": report, "html": HTML}



@pytest.mark.parametrize("substituted", [False, True])
def test_correcting_report_publishes_new_identity_and_retires_old_original(tmp_path, monkeypatch, substituted):
    service = librarian(tmp_path)
    covered = document(service)
    review_draft(tmp_path, HTML, [covered])
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    request = {
        "operation_id": "original", "draft_id": draft["draft_id"],
        "title": "Finding", "summary": "Research overview", "covered_docs": [covered],
    }
    service.request_report("create", request, token=TOKEN, origin=ORIGIN)
    old, = service.decide("original", "confirm", token=TOKEN, origin=ORIGIN)["results"]
    old_id = old["report_id"]
    with pytest.raises(CommandError, match="另起任务"):
        service.request_report("replace", {
            **request, "operation_id": "same-task", "replaces_report_id": old_id,
        }, token=TOKEN, origin=ORIGIN)

    origin = "agent:correction"
    corrected_html = "<h1>Corrected finding</h1>"
    review_draft(tmp_path, corrected_html, [covered])
    draft = service.stage_report(corrected_html, token=TOKEN, origin=origin)
    correction = {
        **request, "operation_id": "bad-correction", "draft_id": draft["draft_id"],
        "title": "Corrected finding", "replaces_report_id": old_id,
    }
    with pytest.raises(CommandError):
        service.request_report("replace", {**correction, "covered_docs": []}, token=TOKEN, origin=origin)
    assert service.open_report(old_id, token=TOKEN)["html"] == HTML

    service.request_report("replace", correction, token=TOKEN, origin=origin)

    def file_unavailable(*args, **kwargs):
        raise PermissionError("Archive file unavailable")

    with monkeypatch.context() as write_failure:
        write_failure.setattr(os, "link", file_unavailable)
        returned = service.decide("bad-correction", "confirm", token=TOKEN, origin=origin)
    assert returned["status"] == "returned"
    assert service.open_report(old_id, token=TOKEN)["html"] == HTML
    assert service.list_reports(token=TOKEN) == [old]

    correction["operation_id"] = "correction"
    service.request_report("replace", correction, token=TOKEN, origin=origin)
    assert service.open_report(old_id, token=TOKEN)["html"] == HTML
    old_path = Path(old["file_path"])
    if substituted:
        old_path.write_text("Unrelated file", encoding="utf-8")
    decision = service.decide("correction", "confirm", token=TOKEN, origin=origin)
    assert decision["status"] == "confirmed"
    new, = decision["results"]
    assert new["report_id"] != old_id and new["replaces_report_id"] == old_id
    if substituted:
        assert old_path.read_text(encoding="utf-8") == "Unrelated file"
    else:
        assert not old_path.exists()
    reopened = librarian(tmp_path)
    assert reopened.open_report(new["report_id"], token=TOKEN) == {"report": new, "html": corrected_html}
    assert reopened.list_reports(token=TOKEN) == [new]
    with pytest.raises(CommandError, match="报道已删除") as error:
        reopened.open_report(old_id, token=TOKEN)
    assert error.value.code == "report_deleted"
    with pytest.raises(CommandError, match="报道已删除"):
        reopened.request_report("import", {"operation_id": "import-old", "report": old}, token=TOKEN, origin=origin)
    assert reopened.decide("correction", "confirm", token=TOKEN, origin=origin) == decision


def test_interrupted_file_publication_is_recovered_before_retrying_a_correction(tmp_path, monkeypatch):
    service = librarian(tmp_path)
    covered = document(service)
    review_draft(tmp_path, HTML, [covered])
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    request = {"operation_id": "original", "draft_id": draft["draft_id"], "title": "Finding",
               "summary": "Evidence", "covered_docs": [covered]}
    service.request_report("create", request, token=TOKEN, origin=ORIGIN)
    old, = service.decide("original", "confirm", token=TOKEN, origin=ORIGIN)["results"]
    correction_origin = "agent:separate-correction"
    corrected_html = "<h1>Corrected original</h1>"
    review_draft(tmp_path, corrected_html, [covered])
    draft = service.stage_report(corrected_html, token=TOKEN, origin=correction_origin)
    service.request_report("replace", {**request, "operation_id": "correction", "draft_id": draft["draft_id"],
        "replaces_report_id": old["report_id"]}, token=TOKEN, origin=correction_origin)

    link = os.link

    def interrupted_after_write(*args, **kwargs):
        link(*args, **kwargs)
        raise RuntimeError("Stopped before registration committed")

    with monkeypatch.context() as failure:
        failure.setattr(os, "link", interrupted_after_write)
        with pytest.raises(RuntimeError, match="Stopped before registration committed"):
            service.decide("correction", "confirm", token=TOKEN, origin=correction_origin)

    reopened = librarian(tmp_path)
    assert reopened.list_reports(token=TOKEN) == [old]
    old_path = Path(old["file_path"])
    assert list(old_path.parent.glob("*.html")) == [old_path]
    assert reopened.open_report(old["report_id"], token=TOKEN)["html"] == HTML
    corrected, = reopened.decide("correction", "confirm", token=TOKEN, origin=correction_origin)["results"]
    assert reopened.open_report(corrected["report_id"], token=TOKEN)["html"] == corrected_html


def test_import_report_without_html_preserves_id_hash_and_coverage_positions(tmp_path):
    service = librarian(tmp_path)
    missing_first, present_offline, missing_last = ["d-" + value * 32 for value in "abc"]
    report_id = "r-" + "d" * 32
    digest = hashlib.sha256(HTML.encode("utf-8")).hexdigest()

    def import_offline_document(identity, operation_id):
        return seed_offline_document(service, {"source_id": identity, "sha256": "1" * 64,
                                               "title": "Offline evidence", "summary": "No local copy"})

    assert import_offline_document(present_offline, "offline")["file_path"] is None
    request = {"operation_id": "report-import", "report": {
        "report_id": report_id, "sha256": digest, "title": "Imported report",
        "summary": "Original HTML is unavailable",
        "covered_docs": [missing_first, present_offline, missing_last],
    }}
    service.request_report("import", request, token=TOKEN, origin=ORIGIN)
    assert service.list_reports(token=TOKEN) == []
    decision = service.decide("report-import", "confirm", token=TOKEN, origin=ORIGIN)
    assert decision["status"] == "confirmed"
    imported, = decision["results"]
    assert imported["report_id"] == report_id
    assert imported["sha256"] == digest
    assert imported["file_path"] is None
    assert imported["status"] == "completed"
    assert imported["covered_docs"] == ["d-unknown", present_offline, "d-unknown"]
    assert [row["source_id"] for row in service.list_sources(token=TOKEN)] == [present_offline]

    import_offline_document(missing_first, "found-first")
    import_offline_document(missing_last, "found-last")
    assert librarian(tmp_path).open_report(report_id, token=TOKEN) == {"report": imported, "html": None}


def test_import_report_attaches_only_matching_cached_html(tmp_path):
    service = librarian(tmp_path)
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    report_id = "r-" + "b" * 32
    request = {"operation_id": "import-with-html", "draft_id": draft["draft_id"], "report": {
        "report_id": report_id, "sha256": "4" * 64, "title": "Original HTML available",
        "summary": "Transferred report", "covered_docs": ["d-unknown"],
    }}
    with pytest.raises(CommandError) as error:
        service.request_report("import", request, token=TOKEN, origin=ORIGIN)
    assert error.value.code == "hash_mismatch"
    request["report"]["sha256"] = draft["sha256"]
    service.request_report("import", request, token=TOKEN, origin=ORIGIN)
    result = service.decide("import-with-html", "confirm", token=TOKEN, origin=ORIGIN)
    entry, = result["results"]
    assert librarian(tmp_path).open_report(report_id, token=TOKEN) == {"report": entry, "html": HTML}
    with pytest.raises(CommandError) as error:
        service.request_report("import", {**request, "operation_id": "unrelated-import"}, token=TOKEN, origin=ORIGIN)
    assert error.value.code == "immutable_report"


def test_unconfirmed_import_does_not_claim_a_file_at_its_future_path(tmp_path):
    service = librarian(tmp_path)
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    identity = "r-" + "b" * 32
    service.request_report("import", {"operation_id": "import", "draft_id": draft["draft_id"], "report": {
        "report_id": identity, "sha256": draft["sha256"], "title": "Imported report", "summary": "Evidence",
        "covered_docs": ["d-unknown"],
    }}, token=TOKEN, origin=ORIGIN)
    path = tmp_path / "archive" / "originals" / "reports" / f"{identity}.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HTML, encoding="utf-8")

    reopened = librarian(tmp_path)
    assert reopened.list_reports(token=TOKEN) == []
    assert reopened.decide("import", "reject", token=TOKEN, origin=ORIGIN)["status"] == "rejected"
    assert path.read_text(encoding="utf-8") == HTML


def test_import_retains_correction_provenance_and_requires_a_new_task_to_correct(tmp_path):
    service = librarian(tmp_path)
    covered = document(service)
    previous = "r-" + "1" * 32
    successor = "r-" + "2" * 32
    original = {"sha256": "a" * 64, "title": "Original", "summary": "Evidence", "covered_docs": [covered]}
    for identity, extra in ((previous, {}), (successor, {"replaces_report_id": previous})):
        service.request_report("import", {"operation_id": identity, "report": {
            **original, "report_id": identity, **extra,
        }}, token=TOKEN, origin=ORIGIN)
        service.decide(identity, "confirm", token=TOKEN, origin=ORIGIN)
    assert service.open_report(successor, token=TOKEN)["report"]["replaces_report_id"] == previous
    assert service.open_report(previous, token=TOKEN)["report"]["report_id"] == previous
    staged = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    with pytest.raises(CommandError, match="另起任务"):
        service.request_report("replace", {
            "operation_id": "same-import-task", "title": "Correction", "summary": "Evidence",
            "draft_id": staged["draft_id"], "covered_docs": [covered], "replaces_report_id": successor,
        }, token=TOKEN, origin=ORIGIN)


def test_confirmed_reassessment_changes_the_projection_without_rewriting_the_report(tmp_path):
    service = librarian(tmp_path)
    covered = document(service)
    review_draft(tmp_path, HTML, [covered])
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    service.request_report("create", {
        "operation_id": "publication", "draft_id": draft["draft_id"],
        "title": "Finding", "summary": "Research overview", "covered_docs": [covered],
    }, token=TOKEN, origin=ORIGIN)
    original, = service.decide("publication", "confirm", token=TOKEN, origin=ORIGIN)["results"]
    identity = original["report_id"]
    assessment = {"decision": "invalid", "basis": "interpretation", "reason": "The primary reading reverses the result.",
                  "evidence": "Table 2 gives a negative estimate, while the headline claims an increase."}
    card = service.request_report("assess", {"operation_id": "reassessment", "report_id": identity, **assessment},
                                  token=TOKEN, origin=ORIGIN)
    assert card["status"] == "pending"
    assert service.view_report(identity, token=TOKEN) == original
    assert service.decide("reassessment", "confirm", token=TOKEN, origin=ORIGIN)["status"] == "confirmed"

    reopened = librarian(tmp_path)
    assert reopened.open_report(identity, token=TOKEN) == {"report": {**original, "assessment": assessment}, "html": HTML}
    assert reopened.list_reports(token=TOKEN) == [{**original, "assessment": assessment}]
    assert Path(original["file_path"]).read_bytes() == HTML.encode("utf-8")

    disagreement = {**assessment, "decision": "questionable", "basis": "disagreement"}
    with pytest.raises(CommandError, match="重评依据"):
        reopened.request_report("assess", {"operation_id": "disagreement", "report_id": identity, **disagreement},
                                token=TOKEN, origin=ORIGIN)
    assert reopened.view_report(identity, token=TOKEN)["assessment"] == assessment

    later_decisions = [
        {"decision": "questionable", "basis": "methodology", "reason": "The effect still needs verification.",
         "evidence": "Appendix A reveals a cohort mismatch, but its size is not documented."},
        {"decision": "completed", "basis": "correction", "reason": "The cited effect and cohort were verified.",
         "evidence": "The corrected reading of Appendix A matches the analysis and report."},
    ]
    for index, newer in enumerate(later_decisions):
        request_id = f"reassessment-{index}"
        reopened.request_report("assess", {"operation_id": request_id, "report_id": identity, **newer},
                                token=TOKEN, origin=ORIGIN)
        reopened.decide(request_id, "confirm", token=TOKEN, origin=ORIGIN)
        assert librarian(tmp_path).open_report(identity, token=TOKEN) == {
            "report": {**original, "assessment": newer}, "html": HTML,
        }
    assert reopened.decide("reassessment", "confirm", token=TOKEN, origin=ORIGIN)["results"][0]["assessment"] == assessment
    assert len(reopened.list_reports(token=TOKEN)) == 1

def test_clearing_role_cache_preserves_archive_originals(tmp_path):
    from cache.task_cache import TaskCache
    cache = TaskCache(tmp_path)
    original = b"<p>Source evidence.</p>"
    ref = cache.put(original, "text/html")["cache_ref"]
    assert cache.read(ref) == (original, "text/html")
    service = librarian(tmp_path)
    covered = document(service)
    review_draft(tmp_path, HTML, [covered])
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    service.request_report("create", {"operation_id":"publish", "draft_id":draft["draft_id"],
        "title":"Report", "summary":"Summary", "covered_docs":[covered]}, token=TOKEN, origin=ORIGIN)
    report = service.decide("publish", "confirm", token=TOKEN, origin=ORIGIN)["results"][0]
    cache.clear()
    with pytest.raises(CommandError) as unavailable:
        cache.read(ref)
    assert unavailable.value.code == "cache_unavailable"
    assert service.open_report(report["report_id"], token=TOKEN)["html"] == HTML
    assert Path(service.view_source(covered, token=TOKEN)["file_path"]).read_bytes() == original

def test_assigned_report_reconciliation_checks_original_quotes_and_keeps_hpedia_read_only(tmp_path):
    from hostrun.report_reconciliation import Reconciliation
    service = librarian(tmp_path)
    covered = document(service)
    review_draft(tmp_path, HTML, [covered])
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    service.request_report("create", {"operation_id":"publish","draft_id":draft["draft_id"],"title":"Finding",
                           "summary":"Overview","covered_docs":[covered]}, token=TOKEN, origin=ORIGIN)
    report = service.decide("publish","confirm",token=TOKEN,origin=ORIGIN)["results"][0]
    service.request_frontier("create", {"schema_version":1,"operation_id":"focus","question":"Research progress?",
                                        "description":"Compare confirmed results."},
                             token=TOKEN, origin=ORIGIN)
    frontier = service.decide("focus","confirm",token=TOKEN,origin=ORIGIN)["results"][0]
    before = service.list_frontiers(token=TOKEN)
    request = [{"type":"report-reconciliation-request","value":{"report_id":report["report_id"]}}]
    review = Reconciliation(tmp_path, TOKEN, request)
    context = review.context({})
    assert "Confirmed research." in context["text"]
    assert any(row["id"] == frontier["frontier_id"] and row["context"] == "Compare confirmed results."
               for row in context["candidates"])
    value = {"report_id":report["report_id"],"outcome":"matched","matches":[{
        "kind":"frontier","id":frontier["frontier_id"],"quote":"Confirmed research.","finding":"Research confirmed."}]}
    review.validate([{"type":"report-reconciliation","value":value}])
    review.validate([{"type":"report-reconciliation","value":{**value,"outcome":"no_match","matches":[]}}])
    with pytest.raises(CommandError):
        review.validate([{"type":"report-reconciliation","value":{**value,"matches":[{**value["matches"][0],"quote":"Invented"}]}}])
    assert service.list_frontiers(token=TOKEN) == before

def test_editor_returns_two_article_selections_that_share_one_material(tmp_path):
    from hostrun.article_work import ArticleSelection
    from cache.task_cache import TaskCache
    ref = TaskCache(tmp_path).put(b"Material original", "text/plain")["cache_ref"]
    editor = ArticleSelection(tmp_path, TOKEN, [{"type":"material-list","value":{"ids":[ref]}}])
    assert editor.context({"action":"read_material","index":0})["text"] == "Material original"
    item = {"material_ref":ref,"reason":"Direct evidence","summary":"Observed result"}
    articles = [{"type":"article-selection","value":{"topic":topic,"materials":[item]}} for topic in ("Method","Results")]
    editor.validate(articles)
    with pytest.raises(CommandError):
        editor.validate([{"type":"article-selection","value":{"topic":"Bad","materials":[{**item,"material_ref":"example-else"}]}}])

def test_writer_stages_one_ready_article_and_returns_other_article_gap(tmp_path):
    from hostrun.article_work import ArticleWriting
    from cache.task_cache import TaskCache
    cache = TaskCache(tmp_path)
    ref = cache.put(b"Original data", "text/html")["cache_ref"]
    material = {"material_ref":ref,"reason":"First-hand evidence","summary":"Original data"}
    def writer(topic):
        return ArticleWriting(tmp_path,TOKEN,[{"type":"article-selection","value":{"topic":topic,"materials":[material]}}])
    ready, waiting = writer("Ready"), writer("Needs evidence")
    assert ready.context({"action":"read_material","index":0})["text"] == "Original data"
    stage = ready.context({"action":"stage_draft","html":"<p>Ready report</p>","coveredIndices":[0],"requestId":"stage"})
    ready.validate(stage["instances"])
    draft = stage["instances"][0]["value"]
    assert draft["topic"] == "Ready" and draft["covered_materials"] == [ref]
    assert cache.read(draft["cache_ref"]) == (b"<p>Ready report</p>","text/html")
    waiting.validate([{"type":"evidence-gap","value":{"question":"Need replication data"}}])
    with pytest.raises(CommandError):
        waiting.validate(stage["instances"])

def test_new_report_rejects_unreviewed_draft_while_existing_import_opens(tmp_path):
    service = librarian(tmp_path)
    covered = document(service)
    draft = service.stage_report(HTML, token=TOKEN, origin=ORIGIN)
    submission = {"operation_id":"new","draft_id":draft["draft_id"],"title":"Report","summary":"Summary",
                  "covered_docs":[covered]}
    with pytest.raises(CommandError) as denied:
        service.request_report("create", submission, token=TOKEN, origin=ORIGIN)
    assert denied.value.code == "review_required"
    prior = {"report_id":"r-"+"7"*32,"sha256":draft["sha256"],"title":"Existing","summary":"Summary","covered_docs":[covered]}
    service.request_report("import", {"operation_id":"import","report":prior,"draft_id":draft["draft_id"]},
                           token=TOKEN,origin=ORIGIN)
    service.decide("import","confirm",token=TOKEN,origin=ORIGIN)
    assert service.open_report(prior["report_id"], token=TOKEN)["html"] == HTML

def test_reviewer_distinguishes_requested_changes_from_terms_and_definition_conflicts(tmp_path):
    from hostrun.report_review import ArticleReview
    from cache.task_cache import TaskCache
    cache = TaskCache(tmp_path)
    text = "<p>Each sample doubled.</p><p>Flux means flow.</p><p>Thermal yield means output.</p>"
    draft = cache.put(text.encode(), "text/html")["cache_ref"]
    cards = KnowledgeCardService(tmp_path,token=TOKEN)
    term = cards.create({"schema_version":1,"operation_id":"term","title":"Thermal yield","content":"The fraction recovered."},token=TOKEN)
    reviewer = ArticleReview(tmp_path,TOKEN,[{"type":"article-draft","value":{"topic":"Results","cache_ref":draft,"covered_materials":[]}}])
    assert reviewer.context({"action":"draft"})["text"].startswith("Each sample")
    assert reviewer.context({"action":"term","termId":term["card_id"]})["content"]=="The fraction recovered."
    result = {"draft_ref":draft,"issues":[{"kind":"fact","sentence":"Each sample doubled.","basis":"Only one sample was measured.","change":"Limit the claim."}],
              "explained_terms":[{"term":"Flux","sentence":"Flux means flow."}],
              "definition_conflicts":[{"term":"Thermal yield","sentence":"Thermal yield means output.",
                                       "pedia_id":term["card_id"],"pedia_quote":"The fraction recovered."}]}
    reviewer.validate([{"type":"article-review","value":result}])
    assert cache.read(draft)[0].decode()==text
    assert cards.view(term["card_id"],token=TOKEN)["version"] == 1
    with pytest.raises(CommandError):
        reviewer.validate([{"type":"article-review","value":{**result,"issues":[{**result["issues"][0],"sentence":"Invented."}]}}])


def test_reviewed_publication_replays_after_clearing_cache(tmp_path):
    from queue import Queue
    from hostrun.desktop_worker import DesktopWorker
    from cache.task_cache import TaskCache

    service = librarian(tmp_path)
    source_id = document(service)
    review_id = review_draft(tmp_path, HTML, [source_id])
    owner = DesktopWorker()
    owner.home, owner.task_id, owner.events = tmp_path, "report-task", Queue()
    fields = {"review_id": review_id, "title": "Review", "summary": "Finding"}
    event = {"requestId": "accepted-report", "fields": fields}
    owner._report_request(service, "publish_reviewed", event, token=TOKEN)
    confirmed = service.decide(event["requestId"], "confirm", token=TOKEN, origin=ORIGIN)
    TaskCache(tmp_path).clear()
    assert owner._report_request(service, "publish_reviewed", event, token=TOKEN) == confirmed
    with pytest.raises(CommandError) as error:
        owner._report_request(service, "publish_reviewed", {**event, "fields": {**fields, "title": "Different"}}, token=TOKEN)
    assert error.value.code == "operation_conflict"

def test_cache_clear_retries_file_cleanup_after_a_windows_sharing_failure(tmp_path, monkeypatch):
    from pathlib import Path
    from cache.task_cache import TaskCache
    from hostrun.agent_service import CommandError

    cache = TaskCache(tmp_path)
    first = cache.put(b"<p>first</p>", "text/html", file_backed=True)
    second = cache.put(b"<p>second</p>", "text/html", file_backed=True)
    blocked = Path(second["file_path"])
    unlink = Path.unlink
    def locked_unlink(path, *args, **kwargs):
        if path == blocked:
            raise PermissionError("file is open")
        return unlink(path, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", locked_unlink)
        assert cache.clear(operation_id="clear") == {"cleared": 2}
        for file in (first, second):
            with pytest.raises(CommandError):
                cache.original_for_handoff(file["file_path"])
        assert blocked.is_file()
    assert TaskCache(tmp_path).clear(operation_id="clear") == {"cleared": 2}
    assert not blocked.exists()

def test_writer_and_reviewer_share_frozen_reference_version(tmp_path):
    from hostrun.article_work import ArticleWriting
    from hostrun.report_review import ArticleReview
    from library.writer_reference.writer_reference import change_reference
    from hostrun.managed_database import database_connection
    from cache.task_cache import TaskCache

    with database_connection(tmp_path) as db, db:
        doc = change_reference(db, "save_doc", "example",
                               {"title":"Opening", "summary":"Short opening", "html":"<p>Original.</p>"})
        code = change_reference(db, "save_code", "code", {"text":"Use metric units."})
    ref = TaskCache(tmp_path).put(b"Source data", "text/plain")["cache_ref"]
    selection = [{"type":"article-selection", "value":{"topic":"Measured result", "materials":[
        {"material_ref":ref, "reason":"Measurement", "summary":"Observed data"}]}}]
    writer = ArticleWriting(tmp_path, TOKEN, selection)
    with database_connection(tmp_path) as db, db:
        change_reference(db, "delete_doc", "delete", {**doc, "expected_version":1})
        change_reference(db, "save_code", "edit", {**code, "text":"Use feet.", "expected_version":1})
    basis = writer.context({"action":"writing_references"})
    assert [rule["text"] for rule in basis["codes"]] == ["Use metric units."]
    writer.context({"action":"read_material", "index":0})
    draft = writer.context({"action":"stage_draft", "coveredIndices":[0], "html":"<p>Measured.</p>"})
    reviewer = ArticleReview(tmp_path, TOKEN, draft["instances"])
    assert reviewer.context({"action":"writing_references"}) == basis
    assert reviewer.context({"action":"open_example", "referenceId":doc["reference_id"]})["text"] == "<p>Original.</p>"
    revised = ArticleWriting(tmp_path, TOKEN, selection).context({"action":"writing_references"})
    assert revised["version_id"] != basis["version_id"] and revised["examples"] == []
    assert revised["codes"][0]["text"] == "Use feet."

def test_scoped_conflict_resumes_original_version_only_after_explorer_reply(tmp_path):
    from hostrun.agent_service import AgentService
    from hostrun.role_communication import bind_context
    from hostrun.managed_database import database_connection
    from library.writer_reference.writer_reference import change_reference
    from library.pedia.frontier import FrontierService
    from tests.knowledge.test_frontier import frontier_command

    service = AgentService(tmp_path, token=TOKEN)
    task = service.create_task({"schema_version":1, "operation_id":"task", "title":"Write"}, token=TOKEN)
    frontier = FrontierService(tmp_path, token=TOKEN).create(frontier_command(), token=TOKEN)["frontier_id"]
    with database_connection(tmp_path) as db, db:
        change_reference(db, "save_code", "global", {"text":"Use imperial units."})
        ids = [change_reference(db, "save_code", text, {"text":text,"frontier_id":frontier})["reference_id"]
               for text in ("Use meters.", "Use feet.", "Omit units.")]
    selection = {"type":"article-selection", "value":{"topic":"Distances","materials":[]}}
    scope = {"type":"writing-frontier", "value":{"frontier_id":frontier}}
    def writer(instances, version, child):
        return bind_context(tmp_path, TOKEN, "char-executor", {"instances":[selection,*instances]},
                            child={"task_id":task["task_id"],"input_version":version,"child_id":child})
    original = writer([scope], 1, "first")
    basis = original.context({"action":"writing_references"})
    assert [c["text"] for c in basis["codes"]] == ["Use imperial units.", "Use meters.", "Use feet.", "Omit units."]
    assert len(writer([], 1, "global-only").context({"action":"writing_references"})["codes"]) == 1
    with pytest.raises(CommandError):
        original.context({"action":"request_choice","codeIds":[basis["codes"][0]["reference_id"],ids[0]]})
    question = original.context({"action":"request_choice","codeIds":ids[:2]})["instances"]
    original.validate(question)
    from hostrun.role_communication import validate_child_delivery
    validate_child_delivery("char-executor", {"instances":[selection,scope],"requiredTypes":["article-draft"]}, question)
    with pytest.raises(CommandError):
        writer([scope], 1, "bypass")
    recovered = writer([scope], 1, "first")
    assert recovered.context({"action":"writing_references"})["version_id"] == basis["version_id"]
    choice = {"type":"reference-choice","value":{"version_id":basis["version_id"],"selected_id":ids[1]}}
    with pytest.raises(CommandError):
        writer([choice], 1, "self-elected")
    turn = service.begin_turn({"schema_version":1,"operation_id":"reply","task_id":task["task_id"],
                               "expected_version":1,"text":"2"}, token=TOKEN)
    with pytest.raises(CommandError):
        writer([{**choice, "value":{**choice["value"],"selected_id":ids[0]}}], turn["input_version"], "wrong")
    from hostrun.desktop_worker import DesktopWorker
    owner = DesktopWorker()
    owner.home, owner.task_id, owner.input_version = tmp_path, task["task_id"], turn["input_version"]
    resolved = owner._role_request("char-main", {"type":"writer_reference_request","action":"resolve_choice"})
    assert resolved["instances"] == [selection, choice]
    resumed = writer(resolved["instances"][1:], turn["input_version"], "continued")
    after = resumed.context({"action":"writing_references"})
    assert after["version_id"] == basis["version_id"]
    assert after["choices"] == [{"code_ids":ids[:2], "selected_id":ids[1]}]
    second = resumed.context({"action":"request_choice", "codeIds":ids[1:]})
    retry = writer([choice], turn["input_version"], "continued")
    assert retry.context({"action":"request_choice", "codeIds":ids[1:]}) == second
    retry.validate(second["instances"])


@pytest.mark.parametrize("reply,expected_topic", [("shared", None), ("1", None), ("first/1/1", "A")])
def test_parallel_articles_require_unambiguous_explorer_choice(tmp_path, reply, expected_topic):
    from hostrun.agent_service import AgentService
    from hostrun.desktop_worker import DesktopWorker
    from hostrun.managed_database import database_connection
    from hostrun.role_communication import bind_context
    from library.writer_reference.writer_reference import change_reference

    service = AgentService(tmp_path, token=TOKEN)
    task = service.create_task({"schema_version":1, "operation_id":"task", "title":"Parallel"}, token=TOKEN)
    with database_connection(tmp_path) as db, db:
        ids = [change_reference(db,"save_code",text,{"text":text})["reference_id"] for text in ("Only SI","Only imperial")]
    def bind(topic, child_id, version, extra=()):
        article = {"type":"article-selection","value":{"topic":topic,"materials":[]}}
        return bind_context(tmp_path,TOKEN,"char-executor",{"instances":[article,*extra]},
                            child={"task_id":task["task_id"],"child_id":child_id,"input_version":version})
    for topic, child in (("A","first"),("B","second")):
        bind(topic, child, 1).context({"action":"request_choice","codeIds":ids})
    turn = service.begin_turn({"schema_version":1,"operation_id":"respond","task_id":task["task_id"],
                               "expected_version":1,"text":ids[0] if reply=="shared" else reply}, token=TOKEN)
    owner = DesktopWorker()
    owner.home, owner.task_id, owner.input_version = tmp_path, task["task_id"], turn["input_version"]
    result = owner._role_request("char-main", {"type":"writer_reference_request","action":"resolve_choice"})
    if expected_topic:
        selection, choice = result["instances"]
        assert selection["value"]["topic"] == expected_topic
        bind(expected_topic, "continued", turn["input_version"], [choice])
    else:
        assert len(result["questions"]) == 2
    forged = {"type":"reference-choice","value":{"version_id":"second","selected_id":ids[0]}}
    with pytest.raises(CommandError):
        bind("B", "unselected", turn["input_version"], [forged])

def test_archive_material_identity_survives_reopen(tmp_path):
    service = librarian(tmp_path)
    legacy = document(service)
    material = service.view_source(legacy, token=TOKEN)
    identity = material["horizon_id"]
    assert identity.startswith("m-")
    assert librarian(tmp_path).view_source(identity, token=TOKEN) == material


@pytest.mark.parametrize("precision", ["casual", "serious", "strict"])
def test_report_registration_uses_submission_precision(tmp_path, precision):
    from hostrun.agent_service import AgentService

    agent = AgentService(tmp_path, token=TOKEN)
    turn = agent.begin_turn({"schema_version":1, "operation_id":"turn", "draft":True,
                             "precision":precision, "expected_version":1, "text":"Report"}, token=TOKEN)
    agent.set_precision(turn["task_id"], "strict" if precision != "strict" else "casual", token=TOKEN)
    origin = "agent:" + turn["task_id"]
    service = librarian(tmp_path)
    covered = document(service)
    draft = service.stage_report(HTML, token=TOKEN, origin=origin)
    submission = {"operation_id":"publish","draft_id":draft["draft_id"],"title":"Report","summary":"Summary",
                  "covered_docs":[covered], "precision_turn_id":turn["turn_id"]}
    if precision == "strict":
        with pytest.raises(CommandError) as denied:
            service.request_report("create", submission, token=TOKEN, origin=origin)
        assert denied.value.code == "review_required"
    else:
        card = service.request_report("create", submission, token=TOKEN, origin=origin)
        assert card["status"] == "pending"
        result = service.decide("publish", "confirm", token=TOKEN, origin=origin)
        assert service.open_report(result["results"][0]["report_id"], token=TOKEN)["html"] == HTML


def test_confirmed_pedia_update_records_matching_strict_report_receipt(tmp_path):
    import json
    from types import SimpleNamespace

    from cache.task_cache import TaskCache
    from hostrun.agent_service import AgentService
    from hostrun.desktop_services.strict_delivery import StrictDelivery
    from hostrun.report_review import receipt

    service = librarian(tmp_path)
    source_id = document(service)
    agent = AgentService(tmp_path, token=TOKEN)
    turn = agent.begin_turn({"schema_version":1, "operation_id":"turn", "draft":True,
                             "expected_version":1, "precision":"strict", "text":"Write report"}, token=TOKEN)
    cached = TaskCache(tmp_path, task=turn).put(HTML.encode(), "text/html")["cache_ref"]
    draft = {"type":"article-draft", "value":{"topic":"Report", "cache_ref":cached, "covered_materials":[source_id]}}
    selection = {"type":"article-selection", "value":{"topic":"Report",
                 "materials":[{"material_ref":source_id, "reason":"Evidence", "summary":"Source"}]}}
    child = agent.start_child({"schema_version":1, "operation_id":"draft", "task_id":turn["task_id"],
                               "input_version":turn["input_version"], "role":"char-executor",
                               "input_text":json.dumps({"prompt":"Draft", "instances":[selection]})}, token=TOKEN)
    child = agent.finish_child({"schema_version":1, "operation_id":"draft-finish", "child_id":child["child_id"],
                                "expected_version":child["version"], "status":"succeeded", "candidate":True,
                                "result":"Draft", "instances":[draft]}, token=TOKEN)
    worker = SimpleNamespace(home=tmp_path, task_id=turn["task_id"], service=agent, service_token=TOKEN,
                             library_locations=None)
    library = service.library
    term = library._cards.create({"schema_version":1, "operation_id":"term", "title":"Term",
                                  "content":"Original"}, token=TOKEN)
    delivery = StrictDelivery(worker, turn)
    delivery.stage(child)
    audit = {"decision":"requires_confirmation", "changes":[{"action":"requires_confirmation",
             "entry":term, "proposed_content":"Expanded", "reason":"Broader context"}]}
    with delivery._connect() as db, db:
        db.execute("UPDATE strict_delivery_candidates SET status='requires_confirmation' WHERE child_id=?",
                   (child["child_id"],))
        db.execute("INSERT INTO strict_delivery_audits VALUES(?,?,?)", (child["child_id"], "{}", json.dumps(audit)))
    card, = delivery.update_previews(library)
    assert delivery.decide_update(library, card, "approve") == "approved"
    report_review = receipt(tmp_path, child["child_id"])
    assert report_review["sha256"] == hashlib.sha256(HTML.encode()).hexdigest()
    assert report_review["coverage"] == [{"material_ref":source_id}]
