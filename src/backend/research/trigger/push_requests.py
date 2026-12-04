"""Persist and serialize push requests independently of conversation questions."""

from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from common import append_jsonl, ensure_dir, file_lock, now, read_json, write_json

LEASE_MINUTES = 10


class PushRequests:
    def __init__(self, home: Path):
        self.root = Path(home) / "push-requests"
        self.request_path = self.root / "request.json"

    def init(self) -> None:
        ensure_dir(self.root)

    @contextmanager
    def locked(self):
        self.init()
        with file_lock(self.root / "lock"):
            yield

    def event(self, kind: str, **fields) -> None:
        append_jsonl(self.root / "events.jsonl", {"schema_version": 1, "at": now(), "kind": kind, **fields})

    def status(self) -> dict:
        return {"request": read_json(self.request_path)}

    def request_push(self, source: str, card_id: str | None = None) -> dict:
        with self.locked():
            request = read_json(self.request_path)
            active_lease = False
            if request and request.get("lease_until"):
                try:
                    active_lease = (
                        datetime.fromisoformat(request["lease_until"])
                        > datetime.now().astimezone()
                    )
                except ValueError:
                    active_lease = False
            if request:
                request["sources"] = sorted(set(request.get("sources", []) + [source]))
                request["count"] = int(request.get("count") or 0) + 1
                request["requested_at"] = min(
                    request.get("requested_at") or now(), now()
                )
                if active_lease:
                    request["after_start"] = True
                if card_id and not request.get("card_id"):
                    request["card_id"] = card_id
            else:
                request = {
                    "schema_version": 1,
                    "requested_at": now(),
                    "sources": [source],
                    "card_id": card_id,
                    "count": 1,
                    "after_start": False,
                    "started_at": None,
                    "lease_until": None,
                    "attempts": 0,
                    "last_error": None,
                }
            self._save_request(request)
            self.event("requested", source=source, card_id=card_id)
            return {"ok": True, "request": request}

    def _save_request(self, request: dict) -> None:
        write_json(self.request_path, request)

    def try_start(self, lease_minutes: int = LEASE_MINUTES) -> dict:
        with self.locked():
            return self.try_start_locked(lease_minutes)

    def try_start_locked(self, lease_minutes: int = LEASE_MINUTES) -> dict | None:
        request = read_json(self.request_path)
        if not request:
            return None
        lease_until = request.get("lease_until")
        if lease_until:
            try:
                if datetime.fromisoformat(lease_until) > datetime.now().astimezone():
                    return {"ok": False, "reason": "starting"}
            except ValueError:
                pass
        lease_minutes = max(LEASE_MINUTES, int(lease_minutes or LEASE_MINUTES))
        started = datetime.now().astimezone()
        request["started_at"] = started.isoformat(timespec="seconds")
        request["lease_until"] = (started + timedelta(minutes=lease_minutes)).isoformat(
            timespec="seconds"
        )
        self._save_request(request)
        self.event("started", request=request, lease_minutes=lease_minutes)
        return {
            "ok": True,
            "start": True,
            "card_id": request.get("card_id"),
            "requested_at": request.get("requested_at"),
            "lease_minutes": lease_minutes,
        }

    def finish_start(self, success: bool, error: str | None = None) -> dict:
        with self.locked():
            request = read_json(self.request_path)
            if not request:
                return {"ok": True, "cleared": True}
            if success:
                if request.get("after_start"):
                    request["after_start"] = False
                    request["started_at"] = None
                    request["lease_until"] = None
                    request["requested_at"] = now()
                    self._save_request(request)
                    self.event("request_preserved")
                    return {"ok": True, "cleared": False}
                self.request_path.unlink(missing_ok=True)
                self.event("request_cleared")
                return {"ok": True, "cleared": True}
            request["lease_until"] = None
            request["started_at"] = None
            request["attempts"] = int(request.get("attempts") or 0) + 1
            request["last_error"] = error
            self._save_request(request)
            self.event("request_failed", error=error, attempts=request["attempts"])
            return {"ok": True, "cleared": False, "attempts": request["attempts"]}
