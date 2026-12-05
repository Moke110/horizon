"""Public-behavior tests for K5: knowledge history, preview and non-covering undo.

The seam under test is the authenticated desktop bridge
``knowledge_history_command`` over the three existing owners (Card, Theme and
Frontier). History is derived from each owner's immutable operation receipts
and version chain; undo commits a new owner version and never rewrites an old
snapshot, request or event. No live source, model or GUI is contacted.
"""

from tests.support.legacy_terms import seed_archived_term, seed_legacy_term_receipt, seed_term_sources

import pytest

from hostrun.agent_service import CommandError
from library.pedia.frontier import FrontierService
from library.pedia.knowledge_cards import KnowledgeCardService
from hostrun.knowledge_themes import KnowledgeThemeService


class Clock:
    """Deterministic, strictly increasing timestamps for stable ordering."""

    def __init__(self, start=1000):
        self.now = start

    def __call__(self):
        self.now += 1
        return self.now


def owners(tmp_path, token="s"):
    clock = Clock()
    cards = KnowledgeCardService(tmp_path, token=token, clock=clock)
    themes = KnowledgeThemeService(tmp_path, token=token, cards=cards, clock=clock)
    frontiers = FrontierService(tmp_path, token=token, clock=clock)
    return {"card": cards, "theme": themes, "frontier": frontiers}


def bridge(services, action, kind, identifier, operation_id, *, token="s", **extra):
    from hostrun.desktop_bridge import knowledge_history_command

    command = {
        "action": action, "schema_version": 1, "kind": kind,
        "id": identifier, "operation_id": operation_id,
    }
    command.update(extra)
    return knowledge_history_command(services, command, token=token)


def create_card(cards, operation_id="card-create", **overrides):
    command = {
        "schema_version": 1, "operation_id": operation_id,
        "title": "第一版标题", "content": "第一版内容。", "sources": [],
        "relations": [],
    }
    command.update(overrides)
    return cards.create(command, token="s")


def update_card(cards, card, operation_id, **overrides):
    command = {
        "schema_version": 1, "operation_id": operation_id,
        "card_id": card["card_id"], "expected_version": card["version"],
    }
    command.update(overrides)
    return cards.update(command, token="s")


def create_theme(themes, operation_id="theme-create", **overrides):
    command = {
        "schema_version": 1, "operation_id": operation_id,
        "judgement": "第一版判断。", "conditions": [], "related_cards": [],
        "evidence": [],
    }
    command.update(overrides)
    return themes.create(command, token="s")


def create_frontier(frontiers, operation_id="frontier-create", **overrides):
    command = {
        "schema_version": 1, "operation_id": operation_id,
        "question": "如何长期标定？", "status": "following",
        "scope": {"text": "第一版范围", "alternatives": ["甲"], "sources": ["arxiv"]},
        "hard_constraints": {"must_include": ["精度"], "exclude": []},
        "relations": [],
    }
    command.update(overrides)
    return frontiers.create(command, token="s")


def _versions(page):
    return [entry["version"] for entry in page["entries"]]


def _entry(page, version):
    return next(entry for entry in page["entries"] if entry["version"] == version)


def _change(preview, field):
    return next(change for change in preview["changes"] if change["field"] == field)


def captured_source(materials, monkeypatch):
    from hostrun import library_web

    excerpt = "Calibrated optical sensors measure received radiation every day."
    body = (f"<html><head><title>Observatory report</title></head><body><article>"
            f"<h1>Observatory report</h1><p>{(excerpt + ' ') * 6}</p>"
            f"</article></body></html>").encode()
    monkeypatch.setattr(
        library_web, "fetch_public",
        lambda url, headers: (200, {"Content-Type": "text/html; charset=utf-8"}, body))
    material = materials.register_web({
        "schema_version": 1, "operation_id": "public-source",
        "url": "https://example.org/observatory",
    }, token="s")
    return material, {
        "material_id": material["material_id"],
        "locator": "Results",
        "excerpt": excerpt,
    }


def test_history_derives_every_version_from_existing_owner_receipts(tmp_path):
    services = owners(tmp_path)
    cards = services["card"]
    created = create_card(cards, reason="建立卡片")
    second = update_card(cards, created, "card-update-2", title="第二版标题",
                         reason="修正标题")
    third = update_card(cards, second, "card-update-3", content="第三版内容。")

    seed_legacy_term_receipt(cards, created, reason="建立卡片")
    seed_legacy_term_receipt(cards, second, reason="修正标题")
    seed_legacy_term_receipt(cards, third)
    kind, page = bridge(services, "knowledge_history", "card",
                        created["card_id"], "history-1")

    assert kind == "knowledge_history"
    assert page["operation_id"] == "history-1"
    assert (page["kind"], page["id"]) == ("card", created["card_id"])
    assert page["current_version"] == 3
    assert (page["total"], page["offset"], page["limit"]) == (3, 0, 10)
    assert _versions(page) == [3, 2, 1]

    newest, middle, oldest = page["entries"]
    assert set(newest) == {
        "version", "action", "actor", "time", "reason", "target_version",
        "before", "after", "can_preview"}
    assert newest["action"] == "update"
    assert newest["actor"] == "explorer"
    assert newest["time"] == third["updated_at"]
    assert newest["reason"] is None
    assert newest["target_version"] is None
    assert newest["before"] == second
    assert newest["after"] == third
    assert newest["can_preview"] is False

    assert middle["action"] == "update"
    assert middle["reason"] == "修正标题"
    assert middle["before"] == created
    assert middle["after"] == second

    assert oldest["action"] == "create"
    assert oldest["reason"] == "建立卡片"
    assert oldest["before"] is None
    assert oldest["after"] == created
    assert oldest["can_preview"] is False

    # The caller command and the launch token never appear in the projection.
    assert "command" not in page and "token" not in page
    assert all("command" not in entry for entry in page["entries"])

    # History is a derivation of the immutable receipt rows, not a copy: a
    # second read is identical and old snapshots keep their committed content.
    kind, again = bridge(services, "knowledge_history", "card",
                         created["card_id"], "history-2")
    assert kind == "knowledge_history"
    assert again["entries"] == page["entries"]
    assert again["entries"][-1]["after"] == created


def test_history_pages_and_archived_history_stays_readable(tmp_path):
    services = owners(tmp_path)
    cards = services["card"]
    created = create_card(cards)
    second = update_card(cards, created, "card-update-2", title="第二版标题")
    third = update_card(cards, second, "card-update-3", title="第三版标题")
    for term in (created, second, third):
        seed_legacy_term_receipt(cards, term)
    archived = seed_archived_term(cards, {
        "schema_version": 1, "operation_id": "card-archive",
        "card_id": created["card_id"], "expected_version": third["version"],
    }, token="s")

    kind, page = bridge(services, "knowledge_history", "card",
                        created["card_id"], "history-page", limit=2, offset=1)
    assert kind == "knowledge_history"
    assert page["current_version"] == archived["version"]
    assert (page["total"], page["offset"], page["limit"]) == (4, 1, 2)
    assert _versions(page) == [3, 2]

    kind, whole = bridge(services, "knowledge_history", "card",
                         created["card_id"], "history-whole")
    assert kind == "knowledge_history"
    assert _versions(whole) == [4, 3, 2, 1]
    assert whole["entries"][0]["action"] == "archive"
    assert whole["entries"][0]["can_preview"] is False
    assert all(entry["can_preview"] is False for entry in whole["entries"])

    for invalid in ({"limit": 21}, {"limit": 0}, {"limit": True},
                    {"offset": -1}, {"offset": "0"}):
        with pytest.raises(CommandError) as exc:
            bridge(services, "knowledge_history", "card", created["card_id"],
                   "history-invalid", **invalid)
        assert exc.value.code == "invalid_command"
    with pytest.raises(CommandError) as missing:
        bridge(services, "knowledge_history", "card", "missing", "history-missing")
    assert missing.value.code == "not_found"
    with pytest.raises(CommandError) as bad_kind:
        bridge(services, "knowledge_history", "note", created["card_id"],
               "history-kind")
    assert bad_kind.value.code == "invalid_command"


def test_theme_undo_restores_atomic_evidence_and_reuses_pinned_source(
        tmp_path, monkeypatch):
    services = owners(tmp_path)
    themes = services["theme"]
    material, citation = captured_source(themes.materials, monkeypatch)
    first_evidence = {
        "stance": "supports", "reason": "第一版理由。", "source": citation}
    created = create_theme(themes, evidence=[first_evidence])
    evidence_id = created["evidence"][0]["evidence_id"]
    pinned = created["evidence"][0]["source"]

    second = themes.update({
        "schema_version": 1, "operation_id": "theme-update-2",
        "theme_id": created["theme_id"], "expected_version": 1,
        "judgement": "第二版判断。",
        "evidence": [{"evidence_id": evidence_id, "stance": "supports",
                      "reason": "第二版理由。", "source": citation}],
    }, token="s")
    assert second["evidence"][0]["source"] == pinned
    third = themes.update({
        "schema_version": 1, "operation_id": "theme-update-3",
        "theme_id": created["theme_id"], "expected_version": 2,
        "conditions": ["后来加上的条件"],
    }, token="s")

    kind, preview = bridge(services, "knowledge_undo_preview", "theme",
                           created["theme_id"], "theme-preview",
                           target_version=2)
    assert kind == "knowledge_undo_preview"
    assert preview["can_undo"] is True
    assert {change["field"] for change in preview["changes"]} == {
        "judgement", "evidence"}

    kind, undone = bridge(services, "knowledge_undo", "theme",
                          created["theme_id"], "theme-undo",
                          target_version=2, expected_version=3,
                          preview_token=preview["preview_token"])
    assert kind == "knowledge_undo"
    record = undone["record"]
    assert record["version"] == 4
    assert record["judgement"] == "第一版判断。"
    assert record["conditions"] == ["后来加上的条件"]
    assert record["evidence"][0]["evidence_id"] == evidence_id
    assert record["evidence"][0]["reason"] == "第一版理由。"
    # The historical pinned snapshot reference is reused; no new material
    # version or revalidation is involved.
    assert record["evidence"][0]["source"] == pinned
    assert record["evidence_sufficiency"] == "single_sided"
    assert themes.view(created["theme_id"], token="s") == record

    kind, page = bridge(services, "knowledge_history", "theme",
                        created["theme_id"], "theme-history")
    assert kind == "knowledge_history"
    assert _versions(page) == [4, 3, 2, 1]
    assert page["entries"][0]["action"] == "undo"
    assert page["entries"][0]["target_version"] == 2
    assert page["entries"][-1]["before"] is None


def test_frontier_undo_restores_description_and_keeps_following(tmp_path):
    services = owners(tmp_path)
    frontiers = services["frontier"]
    created = create_frontier(frontiers)
    second = frontiers.update({
        "schema_version": 1, "operation_id": "frontier-update-2",
        "frontier_id": created["frontier_id"],
        "expected_version": 1,
        "description": "第二版说明",
    }, token="s")
    third = frontiers.update({
        "schema_version": 1, "operation_id": "frontier-update-3",
        "frontier_id": created["frontier_id"],
        "expected_version": 2,
        "question": "后来问题",
    }, token="s")

    kind, preview = bridge(services, "knowledge_undo_preview", "frontier",
                           created["frontier_id"], "frontier-preview",
                           target_version=2)
    assert kind == "knowledge_undo_preview"
    assert preview["can_undo"] is True
    assert [change["field"] for change in preview["changes"]] == ["description"]
    assert _change(preview, "description")["proposed"] == created["description"]

    kind, undone = bridge(services, "knowledge_undo", "frontier",
                          created["frontier_id"], "frontier-undo",
                          target_version=2, expected_version=3,
                          preview_token=preview["preview_token"])
    assert kind == "knowledge_undo"
    record = undone["record"]
    assert record["version"] == 4
    assert record["status"] == "following"
    assert undone["record"]["description"] == created["description"]
    assert undone["record"]["description"] == created["description"]
    assert undone["record"]["description"] == created["description"]
    assert undone["record"]["question"] == third["question"]
    assert record["question"] == third["question"]
    assert frontiers.view(created["frontier_id"], token="s") == record

    kind, page = bridge(services, "knowledge_history", "frontier",
                        created["frontier_id"], "frontier-history")
    assert kind == "knowledge_history"
    assert _versions(page) == [4, 3, 2, 1]
    assert page["entries"][0]["action"] == "undo"

    # A deleted Frontier keeps readable history but cannot be undone.
    deleted = frontiers.delete({
        "schema_version": 1, "operation_id": "frontier-delete",
        "frontier_id": created["frontier_id"], "expected_version": 4,
    }, token="s")
    kind, preview = bridge(services, "knowledge_undo_preview", "frontier",
                           created["frontier_id"], "frontier-preview-deleted",
                           target_version=2)
    assert kind == "knowledge_undo_preview"
    assert preview["can_undo"] is False
    assert preview["code"] == "invalid_transition"
    kind, page = bridge(services, "knowledge_history", "frontier",
                        created["frontier_id"], "frontier-history-deleted")
    assert kind == "knowledge_history"
    assert page["current_version"] == deleted["version"]
    assert _versions(page) == [5, 4, 3, 2, 1]
    assert all(entry["can_preview"] is False for entry in page["entries"])


def test_undo_rechecks_related_card_on_confirm(tmp_path):
    services = owners(tmp_path)
    cards, themes = services["card"], services["theme"]
    card = create_card(cards)
    theme = create_theme(themes, related_cards=[{"card_id": card["card_id"], "version": 1}])
    second = themes.update({
        "schema_version": 1, "operation_id": "remove-link", "theme_id": theme["theme_id"],
        "expected_version": 1, "related_cards": [],
    }, token="s")
    _, preview = bridge(services, "knowledge_undo_preview", "theme",
                        theme["theme_id"], "preview", target_version=2)
    assert preview["can_undo"]
    seed_archived_term(cards, {"schema_version": 1, "operation_id": "archive-card",
                   "card_id": card["card_id"], "expected_version": 1}, token="s")
    with pytest.raises(CommandError) as rejected:
        bridge(services, "knowledge_undo", "theme", theme["theme_id"], "undo",
               expected_version=2, target_version=2, preview_token=preview["preview_token"])
    assert rejected.value.code == "version_conflict"
    assert themes.view(theme["theme_id"], token="s") == second


def test_legacy_term_sources_are_excluded_from_read_only_history(tmp_path):
    services = owners(tmp_path)
    cards = services["card"]
    created = create_card(cards)
    seed_legacy_term_receipt(cards, created)
    seed_term_sources(cards, created)
    second = update_card(cards, created, "card-update-2", title="修改标题")

    kind, page = bridge(services, "knowledge_history", "card",
                        created["card_id"], "legacy-source-history")
    assert kind == "knowledge_history"
    assert _versions(page) == [1]
    for entry in page["entries"]:
        assert "sources" not in entry["after"]

    _, preview = bridge(services, "knowledge_undo_preview", "card",
                        created["card_id"], "legacy-source-preview", target_version=1)
    assert not preview["can_undo"]
    assert preview["code"] == "undo_not_supported"
    with pytest.raises(CommandError) as read_only:
        bridge(services, "knowledge_undo", "card", created["card_id"], "legacy-source-undo",
               expected_version=second["version"], target_version=1, preview_token="old")
    assert read_only.value.code == "undo_not_supported"
    assert cards.view(created["card_id"], token="s")["title"] == second["title"]


def test_theme_and_frontier_reasons_keep_existing_validation(tmp_path):
    services = owners(tmp_path)
    themes = services["theme"]
    frontiers = services["frontier"]

    with pytest.raises(CommandError) as theme_reason:
        create_theme(themes, operation_id="bad-reason-theme", reason=17)
    assert theme_reason.value.code == "invalid_theme"
    with pytest.raises(CommandError) as frontier_reason:
        create_frontier(frontiers, operation_id="bad-reason-frontier",
                        reason="x" * 501)
    assert frontier_reason.value.code == "invalid_scope"

    theme = create_theme(themes, operation_id="reason-theme")
    frontier = create_frontier(frontiers, operation_id="reason-frontier")
    for kind, service, identifier in (
            ("theme", themes, theme["theme_id"]),
            ("frontier", frontiers, frontier["frontier_id"])):
        kind_name, page = bridge(services, "knowledge_history", kind, identifier,
                                 f"history-reason-{kind}")
        assert kind_name == "knowledge_history"
        assert page["entries"][0]["reason"] is None


def test_current_term_writes_keep_revision_guard_without_extending_legacy_history(tmp_path):
    services = owners(tmp_path)
    cards = services["card"]
    created = create_card(cards)
    updated = update_card(cards, created, "term-edit", content="新的释义", reason="不应写入术语历史")
    assert updated["version"] > created["version"]
    with pytest.raises(CommandError) as stale:
        update_card(cards, created, "term-stale", content="过期草稿")
    assert stale.value.code == "version_conflict"
    _, page = bridge(services, "knowledge_history", "card", created["card_id"], "term-history")
    assert page["entries"] == []
    assert page["current_version"] is None

def test_deleted_term_history_preview_is_read_only(tmp_path):
    from hostrun.domain_operations import _DesktopOperations

    services = owners(tmp_path)
    cards = services["card"]
    term = create_card(cards)
    seed_legacy_term_receipt(cards, term)
    librarian = _DesktopOperations(cards, token="s")
    librarian.request("delete", {
        "schema_version": 1, "operation_id": "delete-term",
        "card_id": term["card_id"], "expected_version": term["version"],
    }, token="s", origin="gui")
    librarian.decide("delete-term", "confirm", token="s", origin="gui")
    _, preview = bridge(services, "knowledge_undo_preview", "card", term["card_id"],
                        "deleted-term-preview", target_version=term["version"])
    assert preview["code"] == "undo_not_supported"
    assert not preview["can_undo"]

def test_frontier_undo_counts_legacy_summary_and_accepts_corrected_text(tmp_path):
    from library.locations import PediaLocations
    from library.pedia.database import pedia_execute

    home = tmp_path / "home"
    locations = PediaLocations(tmp_path / "project", home)
    locations.create_pedia("Original", str(tmp_path / "original"), "private")
    frontiers = FrontierService(home, token="s", locations=locations)
    services = {"frontier": frontiers}
    item = create_frontier(frontiers,description="Old valid overview.")
    previous = " a" * 101
    newer = frontiers.update({
        "schema_version":1, "operation_id":"entry-update", "frontier_id":item["frontier_id"],
        "expected_version":1, "description":"New short overview.",
    },token="s")
    with frontiers._connect() as db, db:
        pedia_execute(db, "UPDATE {pedia}.frontier_operations SET result=json_set(result,'$.description',?) WHERE operation_id=?",
                   (previous,"frontier-create"))
    _, preview = bridge(services,"knowledge_undo_preview","frontier",item["frontier_id"],"preview",target_version=2)
    assert preview["writing"]["description"]["tokens"] == 101
    assert preview["writing"]["description"]["limit"] == 100

    original_owner = locations.current("pedia")["identity"]
    clone = locations.create_pedia("Clone", str(tmp_path / "clone"), "private")
    with locations.read_pedia(original_owner), frontiers._connect() as db:
        owner_rows = {table: pedia_execute(db, f"SELECT * FROM {{pedia}}.{table}").fetchall()
                      for table in ("frontiers", "frontier_operations")}
    with locations.read_pedia(clone["identity"]), frontiers._connect() as db, db:
        for table, rows in owner_rows.items():
            for row in rows:
                values = ",".join("?" for _ in row)
                pedia_execute(db, f"INSERT INTO {{pedia}}.{table} VALUES ({values})", row)
    with locations.read_pedia(clone["identity"]):
        with pytest.raises(CommandError, match="预览已变化"):
            bridge(services,"knowledge_undo","frontier",item["frontier_id"],"cross-owner",
                   target_version=2, expected_version=2, preview_token=preview["preview_token"],
                   corrections={"description":" a"*100})
    locations.browse_pedia(original_owner)
    arguments = dict(target_version=2,expected_version=newer["version"],preview_token=preview["preview_token"])
    with pytest.raises(CommandError,match="超过上限"):
        bridge(services,"knowledge_undo","frontier",item["frontier_id"],"bad-undo",**arguments)
    assert frontiers.view(item["frontier_id"],token="s")["version"] == 2
    _, reply = bridge(services,"knowledge_undo","frontier",item["frontier_id"],"valid-undo",
                      corrections={"description":" a"*100},**arguments)
    assert reply["record"]["description"] == " a"*100
    with frontiers._connect() as db:
        assert pedia_execute(db, "SELECT json_extract(result,'$.description') FROM {pedia}.frontier_operations WHERE operation_id=?",
                          ("frontier-create",)).fetchone() == (previous,)
