"""knowledge CLI: mirror the local knowledge layer into Bitable and compare."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from archive import migrate as migration
from archive.cli import _payload
from archive.store import Archive, ArchiveError
from common import emit, now, read_json, read_jsonl
from library.base import LibraryBaseError
from archive._source_store import _SourceStore, LibraryError
from hostrun import layout
from hostrun.base import HostRunError
from knowledge import bitable


def _decision_rows(lib: _SourceStore, path: Path) -> list[dict]:
    rows = read_jsonl(path)
    out = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ValueError(f"Decision row {index} must be an object")
        question = str(row.get("question_id") or row.get("item_id") or "")
        push_id = str(row.get("push_id") or "")
        proposal_id = str(row.get("proposal_id") or "")
        if not question or not proposal_id:
            continue
        push = lib._push_record(push_id) if push_id else {}
        proposal = next(
            (p for p in push.get("proposals") or []
             if p.get("proposal_id") == proposal_id),
            {},
        )
        out.append(
            {
                "决定 ID": str(row.get("decision_id") or f"dec_{question}_{index:02d}"),
                "问题 ID": question,
                "时间": str(row.get("at") or row.get("created_at") or now()),
                "提议 ID": proposal_id,
                "操作": [str(row.get("action") or "拒绝")],
                "目标": str(row.get("target_id") or proposal.get("target_id") or ""),
                "评语": str(row.get("comment") or ""),
                "推送": [{"id": (lib.find("pushes", "推送 ID", push_id) or {}).get("record_id")}]
                if lib.find("pushes", "推送 ID", push_id)
                else [],
            }
        )
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="knowledge", description=__doc__)
    parser.add_argument("--code", help="code directory (default: this checkout)")
    parser.add_argument("--archive", help="archive directory (default: registered archive or <HORIZON-HOME>/horizon-archive)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("sync", help="upsert cards/propositions/evidence/logs into Bitable")
    p.add_argument("--dry-run", action="store_true")

    p = sub.add_parser("compare", help="report drift between local archive and Bitable")

    p = sub.add_parser("pull", help="apply text-only manual edits from Bitable")

    p = sub.add_parser("ledger", help="write the current local text baseline")

    sub.add_parser("config", help="print the Bitable config")
    p = sub.add_parser("card-put", help="create or update a knowledge card")
    p.add_argument("--json")
    p.add_argument("--file")

    p = sub.add_parser("card-get")
    p.add_argument("card_id")

    sub.add_parser("card-list", help="list knowledge cards")

    p = sub.add_parser("prop-put", help="create or replace a proposition")
    p.add_argument("--json")
    p.add_argument("--file")

    p = sub.add_parser("prop-get")
    p.add_argument("prop_id")

    p = sub.add_parser("prop-list")
    p.add_argument("--card", help="filter by knowledge card id")

    p = sub.add_parser("context", help="aggregate card + propositions + history for writer")
    p.add_argument("--card", required=True)
    p.add_argument("--limit", type=int, default=5)

    p = sub.add_parser("apply-proposal")
    p.add_argument("--push-id", required=True)
    p.add_argument("--proposal-id", required=True)

    p = sub.add_parser("apply-group", help="apply one queue item's proposals atomically")
    p.add_argument("--file", required=True, help="queue item / JSON with proposals")
    p.add_argument("--group-id", help="idempotence key (default: item id or file stem)")

    p = sub.add_parser("apply-decisions", help="apply approved publisher decisions")
    p.add_argument("--pending-dir", required=True)
    p.add_argument("--decisions", required=True)

    p = sub.add_parser("migrate-v2", help="migrate a v1 data root (idempotent, backed up)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--rollback", metavar="BACKUP_DIR", help="restore a v1 backup")

    p = sub.add_parser("migrate-v3", help="convert v2 propositions to review + evidence + changelog")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--rollback", metavar="BACKUP_DIR", help="restore a pre-v3 backup")

    p = sub.add_parser("decisions", help="import per-proposal decisions into Base")
    p.add_argument("action", choices=["sync"])
    p.add_argument("--file", default="publisher/decision_rows.jsonl")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--offline", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(layout.cli_argv(argv))
        resolved = layout.resolve_for_cli(args)
    except HostRunError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    layout.export(resolved)
    root = Path(resolved["runtime"])
    store = Archive(root, archive=resolved["archive"])
    try:
        if args.cmd == "sync":
            emit(bitable.sync(root, dry_run=args.dry_run))
        elif args.cmd == "compare":
            result = bitable.compare(root)
            emit(result)
            return 0 if result["ok"] else 1
        elif args.cmd == "pull":
            emit(bitable.pull(root))
        elif args.cmd == "ledger":
            emit(bitable.write_ledger(root))
        elif args.cmd == "config":
            emit(bitable.load_config(root))
        elif args.cmd == "card-put":
            emit(store.put_card(_payload(args)))
        elif args.cmd == "card-get":
            emit(store.get_card(args.card_id))
        elif args.cmd == "card-list":
            emit(store.list_cards())
        elif args.cmd == "prop-put":
            emit(store.put_prop(_payload(args)))
        elif args.cmd == "prop-get":
            emit(store.get_prop(args.prop_id))
        elif args.cmd == "prop-list":
            emit(store.list_props(args.card))
        elif args.cmd == "context":
            emit(store.context(args.card, args.limit))
        elif args.cmd == "apply-proposal":
            emit(store.apply_proposal(args.push_id, args.proposal_id))
        elif args.cmd == "apply-group":
            payload = read_json(Path(args.file)) or {}
            proposals = (
                payload.get("proposals")
                or (payload.get("payload") or {}).get("proposals")
                or []
            )
            group_id = args.group_id or payload.get("id") or Path(args.file).stem
            emit(store.apply_group(proposals, group_id))
        elif args.cmd == "apply-decisions":
            emit(store.apply_decisions(Path(args.pending_dir), Path(args.decisions)))
        elif args.cmd == "migrate-v2":
            if args.rollback:
                emit(migration.rollback(root, args.rollback))
            else:
                emit(migration.migrate(root, dry_run=args.dry_run))
        elif args.cmd == "migrate-v3":
            if args.rollback:
                emit(migration.rollback_v3(root, args.rollback))
            else:
                emit(migration.migrate_v3(root, dry_run=args.dry_run))
        elif args.cmd == "decisions":
            from archive.source_cli import _offline_library
            lib = _offline_library(root)[0] if args.offline else _SourceStore(root)
            path = Path(args.file)
            if not path.is_absolute():
                path = root / path
            rows = _decision_rows(lib, path)
            written = [] if args.dry_run else [
                {"决定 ID": row["决定 ID"],
                 "record_id": lib.upsert("decisions", "决定 ID", row["决定 ID"], row)}
                for row in rows
            ]
            emit({"ok": True, "count": len(written), "written": written})
            return 0
    except (bitable.BitableError, ArchiveError, LibraryError, LibraryBaseError, ValueError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
