from pathlib import Path
from shutil import rmtree

from common import read_jsonl, write_jsonl

RETIRED_DIRECTORIES = ("queue", "proposals", "publisher/pending", "update-kb")
RETIRED_FILES = ("ratings.jsonl", "publisher/decisions.jsonl", "state/editor.yaml")


def retire_legacy_feedback(home: Path) -> None:
    """Drop the retired runtime stores, keeping Knowledge and push files intact."""
    home = Path(home).resolve()
    confirmation = home / "update-kb" / "review" / "confirmation.json"
    if confirmation.is_file() and confirmation.resolve().is_relative_to(home):
        from hostrun import console_gate

        if console_gate.review_completed(home, legacy=True):
            console_gate.set_knowledge_ready(home, True, source="legacy_initialization")
    for name in RETIRED_DIRECTORIES:
        path = home / name
        if not path.parent.resolve().is_relative_to(home):
            continue
        if path.is_symlink():
            path.unlink(missing_ok=True)
        elif path.is_junction():
            path.rmdir()
        elif path.is_dir():
            rmtree(path)
    for name in RETIRED_FILES:
        path = home / name
        if path.parent.resolve().is_relative_to(home):
            path.unlink(missing_ok=True)
    routes = home / "publisher" / "messages.jsonl"
    if routes.is_file() and routes.resolve().is_relative_to(home):
        records = read_jsonl(routes)
        push_routes = [row for row in records if row.get("kind") == "push_file"]
        if len(push_routes) != len(records):
            write_jsonl(routes, push_routes)
    outbox = home / "publisher" / "outbox"
    if outbox.is_dir() and outbox.resolve().is_relative_to(home):
        for prefix in ("rating_", "update_", "proposition_review_", "approval_", "confirmation_", "decision_"):
            for path in outbox.glob(prefix + "*.json"):
                path.unlink(missing_ok=True)
