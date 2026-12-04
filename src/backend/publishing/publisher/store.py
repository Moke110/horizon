"""Publisher-local push delivery records and outbox."""

from __future__ import annotations

from pathlib import Path

from common import append_jsonl, ensure_dir, read_jsonl, write_json


class PublisherStore:
    def __init__(self, home: Path):
        self.home = Path(home)
        self.root = self.home / "publisher"
        self.messages = self.root / "messages.jsonl"
        self.outbox = self.root / "outbox"

    def init(self) -> None:
        ensure_dir(self.outbox)
        self.messages.touch()

    # -------------------------------------------------------------- messages
    def record_message(
        self,
        message_id: str,
        kind: str,
        push_id: str,
        target: str = "",
    ) -> None:
        append_jsonl(
            self.messages,
            {
                "schema_version": 1,
                "message_id": message_id,
                "kind": kind,
                "push_id": push_id,
                "target": target,
            },
        )

    def find_message(self, message_id: str) -> dict | None:
        found = None
        for row in read_jsonl(self.messages):
            if row.get("message_id") == message_id:
                found = row
        return found

    # -------------------------------------------------------------- outbox
    def save_outbox(self, name: str, card: dict) -> Path:
        ensure_dir(self.outbox)
        path = self.outbox / f"{name}.json"
        write_json(path, card)
        return path
