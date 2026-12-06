"""archive CLI — the only writer of the runtime area's archive store."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from archive.store import Archive, ArchiveError
from common import emit, read_json
from hostrun import layout
from hostrun.base import HostRunError


def _payload(args) -> dict:
    if getattr(args, "json", None):
        if args.json == "-":
            return json.load(sys.stdin)
        if args.json.startswith("@"):
            return read_json(Path(args.json[1:]))
        return json.loads(args.json)
    if getattr(args, "file", None):
        if args.file == "-":
            return json.load(sys.stdin)
        return read_json(Path(args.file))
    raise SystemExit("provide --json <json|@file|-> or --file <path>")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="archive", description=__doc__)
    parser.add_argument("--code", help="code directory (default: this checkout)")
    parser.add_argument("--archive", help="archive directory (default: registered archive or <HORIZON-HOME>/horizon-archive)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create layer directories")
    sub.add_parser("reindex", help="rebuild indexes from files")

    p = sub.add_parser("add-paper", help="store a paper (dedupe by source:source_id)")
    p.add_argument("--json")
    p.add_argument("--file")

    p = sub.add_parser("get-paper")
    p.add_argument("paper_id")

    p = sub.add_parser("list-papers")
    p.add_argument("--card", help="filter by knowledge card id")

    p = sub.add_parser("add-push", help="store a generated push")
    p.add_argument("--json")
    p.add_argument("--file")

    p = sub.add_parser("get-push")
    p.add_argument("push_id")

    p = sub.add_parser("list-pushes")
    p.add_argument("--card", help="filter by knowledge card id")

    sub.add_parser("stats")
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
        if args.cmd == "init":
            emit(store.init())
        elif args.cmd == "reindex":
            emit(store.reindex())
        elif args.cmd == "add-paper":
            emit(store.add_paper(_payload(args)))
        elif args.cmd == "get-paper":
            emit(store.get_paper(args.paper_id))
        elif args.cmd == "list-papers":
            emit(store.list_papers(args.card))
        elif args.cmd == "add-push":
            source_dir = Path(args.file).resolve().parent if args.file else None
            emit(store.add_push(_payload(args), source_dir=source_dir))
        elif args.cmd == "get-push":
            emit(store.get_push(args.push_id))
        elif args.cmd == "list-pushes":
            emit(store.list_pushes(args.card))
        elif args.cmd == "stats":
            emit(store.stats())
        else:  # pragma: no cover
            raise ArchiveError(f"unknown command {args.cmd}")
    except ArchiveError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
