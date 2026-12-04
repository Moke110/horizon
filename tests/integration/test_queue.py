"""Push request recovery is independent of retired question records."""

from trigger.push_requests import PushRequests


def test_legacy_question_state_cannot_block_push_requests(tmp_path):
    legacy = tmp_path / "queue"
    legacy.mkdir()
    (legacy / "state.json").write_text(
        '{"items":[{"id":"legacy","status":"failed"}]}', encoding="utf-8"
    )
    requests = PushRequests(tmp_path)
    requests.request_push("scheduled")
    assert requests.try_start()["ok"] is True

    requests.request_push("manual", "checkpoint")
    assert requests.try_start()["reason"] == "starting"
    assert requests.finish_start(True)["cleared"] is False
    assert requests.try_start()["card_id"] == "checkpoint"
    assert requests.finish_start(True)["cleared"] is True
    assert requests.status()["request"] is None
