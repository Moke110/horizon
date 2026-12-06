"""Build Horizon installers on GitHub Actions and download the successful jobs."""

import argparse
import json
import re
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "Moke110/horizon"
WORKFLOW = "installers.yml"
PACKAGES = {
    "windows-x64": "Horizon-windows-x64.exe",
    "macos-arm64": "Horizon-macos-arm64.pkg",
    "linux-amd64": "Horizon-linux-amd64.deb",
}


def gh(*args):
    return subprocess.check_output(["gh", *args], cwd=ROOT, text=True, encoding="utf-8").strip()


def destination(root, timestamp, run_id, staging):
    root.mkdir(parents=True, exist_ok=True)
    for name in (timestamp, f"{timestamp}-{run_id}"):
        directory = root / name
        directory.mkdir(exist_ok=True)
        marker = directory / ".run-id"
        # Atomically publish the complete marker even for concurrent callers.
        with tempfile.NamedTemporaryFile(dir=staging, delete=False) as stream:
            staged = Path(stream.name)
            stream.write(str(run_id).encode("ascii"))
        try:
            try:
                marker.hardlink_to(staged)
            except FileExistsError:
                pass
            if marker.read_text(encoding="ascii") == str(run_id):
                return directory
        finally:
            staged.unlink()
    raise RuntimeError("Conflicting installer run directories")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", type=int, help="Download a previous installer run")
    args = parser.parse_args()
    run_id = args.run_id
    if run_id is None:
        result = gh("workflow", "run", WORKFLOW, "--repo", REPO, "--ref", "main")
        match = re.search(r"/actions/runs/(\d+)", result)
        if not match:
            raise SystemExit(f"GitHub CLI did not return a run URL: {result}")
        run_id = int(match[1])
    api = f"repos/{REPO}/actions/runs/{run_id}"
    while True:
        run = json.loads(gh("api", api))
        if run["path"] != f".github/workflows/{WORKFLOW}" or run["head_branch"] != "main":
            raise SystemExit("Expected the main installer workflow")
        if run["status"] == "completed":
            break
        print(f"Run {run_id}: {run['status']}", flush=True)
        time.sleep(10)
    stamp = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
    staging = ROOT / "tmp" / "installer-downloads"
    staging.mkdir(parents=True, exist_ok=True)
    folder = destination(ROOT / "artifacts", stamp.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ"), run_id, staging)
    print(f"Run {run_id}, commit {run['head_sha']}, destination {folder}")
    failed = False
    for job in json.loads(gh("api", api + "/jobs"))["jobs"]:
        platform = job["name"]
        if platform not in PACKAGES:
            continue
        print(f"{platform}: {job['conclusion']}")
        if job["conclusion"] != "success":
            failed = True
            continue
        try:
            with tempfile.TemporaryDirectory(dir=staging) as tmp:
                gh("run", "download", str(run_id), "--repo", REPO, "--name", platform, "--dir", tmp)
                package = Path(tmp) / PACKAGES[platform]
                if package.stat().st_size == 0:
                    raise ValueError(f"Empty installer: {package.name}")
                package.replace(folder / package.name)
        except (subprocess.CalledProcessError, OSError, ValueError) as error:
            print(f"{platform} download failed: {error}")
            failed = True
    return int(failed or run["conclusion"] != "success")


if __name__ == "__main__":
    raise SystemExit(main())
