from contextlib import nullcontext
from types import SimpleNamespace

from hostrun.desktop_services import desktop


def test_source_startup_removes_legacy_feedback_without_touching_knowledge(tmp_path, monkeypatch):
    retired = {
        "ratings.jsonl": '{"rating_id":"rating-1"}',
        "queue/state.json": '{"items":[{"id":"answer-1","answer":{"verdict":"good"}}]}',
        "queue/events.jsonl": '{"kind":"answered"}',
        "queue/request.json": '{"sources":["scheduled"]}',
        "publisher/pending/change.json": '{"proposal_id":"change-1"}',
        "publisher/decisions.jsonl": '{"proposal_id":"change-1","decision":"approve"}',
        "update-kb/review/decisions.jsonl": '{"decision":"approved"}',
    }
    kept = {
        "archive/cards/formal.json": '{"card_id":"formal","title":"Knowledge"}',
        "library/frontiers/frontier.json": '{"frontier_id":"frontier"}',
        "publisher/attempts.jsonl": '{"push_id":"push-1","state":"sent"}',
    }
    for name, value in (retired | kept).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    monkeypatch.setattr(desktop.desktop_processes, "install", lambda: None)
    monkeypatch.setattr(desktop, "desktop_lock", lambda home: nullcontext(True))
    monkeypatch.setattr(desktop, "serve", lambda resolved: None)
    for _ in range(2):
        desktop._run(SimpleNamespace(code=tmp_path), tmp_path)
        assert all(not (tmp_path / name).exists() for name in retired)
        assert {
            name: (tmp_path / name).read_text(encoding="utf-8") for name in kept
        } == kept
