"""Publisher service: deliver and reconcile push files."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from archive.store import Archive
from common import checkout_root, append_jsonl, emit, now, read_json, read_jsonl, stable_id
from hostrun import layout
from publisher import feishu
from publisher.store import PublisherStore


def _push_path(home: Path, push_id: str) -> Path:
    return Archive(Path(home)).pushes / f"{push_id}.json"


ATTEMPTS_REL = Path("publisher") / "send-attempts.jsonl"


def _attempts_path(home: Path) -> Path:
    return Path(home) / ATTEMPTS_REL


def _attempt_rows(home: Path) -> list[dict]:
    return read_jsonl(_attempts_path(home))


def _append_attempt(home: Path, row: dict) -> None:
    append_jsonl(_attempts_path(home), {"schema_version": 1, "at": now(), **row})


def _latest_attempt(home: Path, push_id: str) -> dict | None:
    rows = [row for row in _attempt_rows(home) if row.get("push_id") == push_id]
    return rows[-1] if rows else None


def _unresolved_attempt(home: Path, push_id: str) -> dict | None:
    """An attempt whose send outcome was never established (or never checked)."""
    latest = _latest_attempt(home, push_id)
    if latest and latest.get("state") in {"sending", "unknown"}:
        return latest
    return None


def resolve_send(
    home: Path,
    push_id: str,
    *,
    message_id: str | None = None,
    not_sent: bool = False,
) -> dict:
    """Reconcile an unknown send explicitly: it landed, or it never left."""
    home = Path(home)
    if bool(message_id) == bool(not_sent):
        return {
            "ok": False,
            "reason": "resolve_needs_one_action",
            "note": "用 --message <message_id>（已在飞书看到）或 --not-sent（确认未发出）",
            "push_id": push_id,
        }
    pending = _unresolved_attempt(home, push_id)
    if not pending:
        return {"ok": False, "reason": "no_unresolved_attempt", "push_id": push_id}
    if message_id:
        store = PublisherStore(home)
        store.init()
        store.record_message(
            str(message_id), "push_file", push_id, target=pending.get("target") or ""
        )
        _append_attempt(
            home,
            {
                "push_id": push_id,
                "attempt_id": pending.get("attempt_id"),
                "state": "sent",
                "message_id": str(message_id),
            },
        )
        return {
            "ok": True,
            "push_id": push_id,
            "state": "sent",
            "message_id": str(message_id),
        }
    _append_attempt(
        home,
        {
            "push_id": push_id,
            "attempt_id": pending.get("attempt_id"),
            "state": "not_sent",
        },
    )
    return {"ok": True, "push_id": push_id, "state": "not_sent"}


def _spawn_log(home: Path, row: dict) -> None:
    try:
        append_jsonl(Path(home) / "publisher" / "trigger.log", row)
    except OSError:
        pass


def _run_cli(home: Path, module: str, *args: str, timeout: int = 600) -> dict:
    """Run another module's CLI synchronously and return its JSON result."""
    repo = checkout_root()
    home = Path(home)
    cmd = [sys.executable, "-m", module, *args]
    env = {**os.environ, **layout.handoff(home)}
    proc = subprocess.run(
        cmd,
        cwd=str(repo),
        env=env,
        capture_output=True,
        text=True,
        # The sibling CLIs always emit UTF-8 (Chinese JSON).  Windows would
        # otherwise decode with the locale code page and crash the reader
        # thread, hiding a successful push-library upload behind a false error.
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    try:
        result = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        result = {"ok": False, "error": (proc.stdout or proc.stderr)[-500:]}
    if proc.returncode != 0 and result.get("ok") is not False:
        result["ok"] = False
    result["exit_code"] = proc.returncode
    if proc.returncode != 0 and not result.get("error"):
        result["error"] = (proc.stderr or "").strip()[-500:]
    return result


def _library_tables(home: Path) -> dict:
    config = read_json(Path(home) / "knowledge" / "base.json") or {}
    return (config.get("tables") or {})


def _spawn_put_push(home: Path, push: dict, file_path: Path) -> dict:
    if Path(file_path).suffix.lower() not in (".html", ".htm"):
        return {"ok": True, "skipped": "legacy_pdf"}
    if not _library_tables(home).get("pushes"):
        return {"ok": True, "skipped": "no_config"}
    try:
        return _run_cli(
            home, "archive.source_cli",
            "put-push", "--push", str(push.get("push_id")), "--html", str(file_path),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        _spawn_log(home, {"schema_version": 1, "at": now(),
                          "kind": "put_push_failed", "error": str(exc)})
        return {"ok": False, "error": str(exc)}


def _duplicate_reason(home: Path, push: dict) -> dict | None:
    """Reject re-sending the same push or another push with an overlapping paper."""
    home = Path(home)
    push_id = push.get("push_id")
    store = PublisherStore(home)
    for row in read_jsonl(store.messages):
        if row.get("kind") == "push_file" and row.get("push_id") == push_id:
            return {"reason": "already_sent", "push_id": push_id}

    papers = set(push.get("paper_ids") or [])
    for path in sorted(Archive(home).pushes.glob("*.json")):
        other = read_json(path) or {}
        if other.get("push_id") == push_id:
            continue
        overlap = papers & set(other.get("paper_ids") or [])
        if overlap:
            return {
                "reason": "duplicate_paper",
                "paper_ids": sorted(overlap),
                "existing_push_id": other.get("push_id"),
            }
    return None


def send_push(
    home: Path,
    push: dict,
    file_path: Path,
    to_user: str,
    dry_run: bool = False,
    identity: str = "bot",
    force: bool = False,
) -> dict:
    """Send the push file (HTML by default, PDF legacy)."""
    home = Path(home)
    store = PublisherStore(home)
    store.init()
    file_path = Path(file_path).expanduser().resolve()
    is_html = file_path.suffix.lower() in (".html", ".htm")
    if not dry_run and not file_path.is_file():
        return {
            "ok": False,
            "reason": "html_not_found" if is_html else "pdf_not_found",
            "file": str(file_path),
        }

    if not dry_run:
        pending = _unresolved_attempt(home, push["push_id"])
        if pending:
            return {
                "ok": False,
                "reason": "send_status_unknown",
                "push_id": push["push_id"],
                "attempt_at": pending.get("at"),
                "note": (
                    "上次发送结果不明：先在飞书核对是否已收到；用 "
                    "`publisher.cli resolve-send --push <id> --message <message_id>` "
                    "登记已送达，或确认未发出后加 --not-sent；不要盲目重发"
                ),
            }

    if not force:
        duplicate = _duplicate_reason(home, push)
        if duplicate:
            return {"ok": False, **duplicate}

    if dry_run:
        file_message_id = f"offline_file_{push['push_id']}"
        store.save_outbox(
            f"file_{push['push_id']}",
            {
                "kind": "push_file",
                "push_id": push["push_id"],
                "target": to_user,
                "file": str(file_path),
                "file_type": "html" if is_html else "pdf",
                "dry_run": True,
            },
        )
    else:
        attempt_id = stable_id("sa", push["push_id"], now())
        _append_attempt(
            home,
            {
                "push_id": push["push_id"],
                "attempt_id": attempt_id,
                "target": to_user,
                "state": "sending",
            },
        )
        try:
            sent = feishu.send_file(to_user, str(file_path), identity)
        except Exception as exc:  # noqa: BLE001 - unknown outcome must be recorded
            _append_attempt(
                home,
                {
                    "push_id": push["push_id"],
                    "attempt_id": attempt_id,
                    "state": "unknown",
                    "error": f"{type(exc).__name__}: {exc}",
                },
            )
            return {
                "ok": False,
                "reason": "send_failed",
                "push_id": push["push_id"],
                "error": f"{type(exc).__name__}: {exc}",
                "note": "发送结果不明：先在飞书核对，再用 resolve-send 处理；不要重发",
            }
        file_message_id = sent["message_id"]
        _append_attempt(
            home,
            {
                "push_id": push["push_id"],
                "attempt_id": attempt_id,
                "state": "sent",
                "message_id": file_message_id,
            },
        )

    store.record_message(file_message_id, "push_file", push["push_id"], target=to_user)
    library = (
        {"ok": True, "skipped": "dry_run"}
        if dry_run
        else _spawn_put_push(home, push, file_path)
    )
    result = {
        "ok": True,
        "dry_run": dry_run,
        "push_id": push["push_id"],
        "file": str(file_path),
        "file_type": "html" if is_html else "pdf",
        "file_message_id": file_message_id,
        "library": library,
    }
    if is_html:
        result["html"] = str(file_path)
        result["html_message_id"] = file_message_id
    else:
        result["pdf"] = str(file_path)
        result["pdf_message_id"] = file_message_id
    return result
