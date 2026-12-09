"""Run Windows Electron acceptance with the real bridge and an isolated sample."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from uuid import uuid4

from common import write_json
from hostrun import desktop, desktop_processes
from hostrun.desktop_services.development_sample import prepare_sample
from hostrun.domain_operations import KnowledgeOperations
from hostrun.desktop_services.workspace_upgrade import prepare_workspaces
from hostrun.workspace_home import source_home
from library.locations import LibraryLocations, PediaLocations
from library.pedia.knowledge_cards import KnowledgeCardService

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.support.legacy_terms import seed_legacy_term_receipt


def add_foreign_entries(run, home, primary):
    locations = PediaLocations(run, home)
    foreign = locations.create_pedia("外部验收知识库", str(run / "foreign-pedia"), "private")
    token = "foreign-entry-fixture"
    cards = KnowledgeCardService(home, token=token, locations=locations)
    librarian = KnowledgeOperations(cards, token=token, locations=locations)
    gui = {"token": token, "origin": "gui"}
    term = cards.create({"schema_version": 1, "operation_id": "foreign-term",
                         "title": "外湾标尺", "aliases": ["外湾尺"], "content": "外湾标尺原始释义。"}, token=token)
    with librarian.library.connect() as db, db:
        db.execute("BEGIN IMMEDIATE")
        for prompt, answer in (
            ("外湾标尺怎样校准？", "外湾校准正文。\n\n资料来源： 外湾原始风浪记录"),
            ("外湾有没有补充记录？", "参考资料： https://example.invalid/tide"),
        ):
            librarian.library.apply_question(db, "create", {
                "schema_version": 1, "prompt": prompt, "answer": answer, "term_ids": [term["card_id"]],
            }, now=librarian.clock(), import_id="q-" + uuid4().hex, preserve_historical_content=True)
    librarian.request_frontier("create", {"schema_version": 1, "operation_id": "foreign-frontier",
                               "question": "外湾风浪会改变读数吗？",
                               "description": "关注外湾观测读数与风浪条件之间的关系。"}, **gui)
    receipt = librarian.decide("foreign-frontier", "confirm", **gui)
    if receipt["status"] != "confirmed":
        raise RuntimeError((foreign["name"], receipt))
    locations.browse_pedia(primary)
    term, = (entry for entry in cards.query(token=token) if entry["title"] == "甲湾标尺")
    seed_legacy_term_receipt(cards, term, reason="历史术语保存理由")
    request = {"schema_version": 1, "operation_id": "agent-acceptance-term",
               "card_id": term["card_id"], "expected_version": term["version"],
               "content": "Agent 审核后的释义。", "reason": "退役后忽略的术语理由"}
    agent = {"token": token, "origin": "agent:term-acceptance"}
    pending = librarian.request("update", request, **agent)
    receipt = librarian.decide(request["operation_id"], "confirm", **agent)
    if "reason" in pending["changes"][0][1] or receipt["status"] != "confirmed":
        raise RuntimeError(("Agent Term confirmation did not retire the reason", receipt))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="Unique directory under checkout tmp")
    parser.add_argument("phase", choices=("write", "read"))
    parser.add_argument("--owner", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    code = Path(__file__).resolve().parents[2]
    run = args.run.resolve()
    primary = code
    if code.parent.name == "worktrees" and code.parent.parent.name == "tmp":
        primary = code.parent.parent.parent
    if not run.is_relative_to(primary / "tmp") or run == primary / "tmp":
        parser.error("Run directory must be under checkout tmp")
    if args.phase == "write" and run.exists():
        parser.error("Write phase requires a fresh run directory")
    prior = run / "write.txt"
    if args.phase == "read" and (not prior.is_file()
                                 or not prior.read_text(encoding="utf-8").startswith("PASS\n")):
        parser.error("Complete the write phase first")
    result = run / f"{args.phase}.txt"
    if not args.owner:
        subprocess.run([sys.executable, str(Path(__file__).resolve()), str(run), args.phase, "--owner"],
                       timeout=90, check=True)
        receipt = result.read_text(encoding="utf-8")
        if not receipt.startswith("PASS\n"):
            raise SystemExit(receipt)
        print(receipt, end="")
        return
    run.mkdir(parents=True, exist_ok=True)
    home = run / "runtime"
    result.unlink(missing_ok=True)
    os.environ.update(HORIZON_HOME=str(home), HORIZON_ACCEPTANCE_RESULT=str(result),
                      HORIZON_ACCEPTANCE_PHASE=args.phase,
                      HORIZON_ACCEPTANCE_MAIN=str(code / "src/desktop/dist/main.cjs"))
    if args.phase == "write":
        prepare_sample(run)
        prepare_workspaces(run, home)
        # Adopt the fixture's legacy Pedia into the production desktop catalog.
        # Its contents are deliberately unchanged to exercise legacy readback.
        pedia = {**LibraryLocations(run).current("pedia"), "kind": "pedia",
                 "name": "隔离验收知识库", "visibility": "private"}
        write_json(home / "pedia-catalog.json", {"entries": [pedia], "selected": pedia["identity"]})
        add_foreign_entries(run, home, pedia["identity"])
        if os.environ.get("HORIZON_ACCEPTANCE_MISSING"):
            locations = PediaLocations(run, home)
            directory = run / "missing-pedia"
            locations.create_pedia("失效验收库", str(directory))
            (directory / "library.sqlite3").rename(directory / "preserved.sqlite3")
    if args.phase == "read" and (run / "originals").exists():
        (run / "originals").rename(run / "originals-offline")
    launch = desktop_processes.GuiProcess

    def launch_with_checks(argv, **kwargs):
        return launch([argv[0], str(Path(__file__).with_name("integrated-desktop.cjs")),
                       *argv[2:]], **kwargs)

    desktop_processes.GuiProcess = launch_with_checks
    desktop._run(SimpleNamespace(code=code, sample=True), source_home(home))


if __name__ == "__main__":
    main()
