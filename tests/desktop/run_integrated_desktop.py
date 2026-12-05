"""Run Windows Electron acceptance with the real bridge and an isolated sample."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from common import write_json
from hostrun import desktop, desktop_processes
from hostrun.desktop_services.development_sample import prepare_sample
from hostrun.desktop_services.workspace_upgrade import prepare_workspaces
from hostrun.workspace_home import source_home
from library.locations import LibraryLocations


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
    os.environ.update(HORIZON_DATA_HOME=str(home), HORIZON_ACCEPTANCE_RESULT=str(result),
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
    launch = desktop_processes.GuiProcess

    def launch_with_checks(argv, **kwargs):
        return launch([argv[0], str(Path(__file__).with_name("integrated-desktop.cjs")),
                       *argv[2:]], **kwargs)

    desktop_processes.GuiProcess = launch_with_checks
    desktop._run(SimpleNamespace(code=code, sample=True), source_home(home))


if __name__ == "__main__":
    main()
