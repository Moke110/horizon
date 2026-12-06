import subprocess
import sys
from pathlib import Path


def test_existing_run_download_is_available():
    script = Path(__file__).resolve().parents[2] / "scripts" / "download_installers.py"
    result = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "--run-id" in result.stdout

def test_macos_package_download_survives_windows_failure(tmp_path, monkeypatch):
    import json
    import runpy

    script = Path(__file__).resolve().parents[2] / "scripts" / "download_installers.py"
    main = runpy.run_path(str(script))["main"]
    def github(*args):
        if args[0] == "run":
            assert args[args.index("--name") + 1] == "macos-arm64"
            (Path(args[-1]) / "Horizon-macos-arm64.pkg").write_bytes(b"installer")
            return ""
        if args[-1].endswith("/jobs"):
            return json.dumps({"jobs": [{"name": "windows-x64", "conclusion": "failure"},
                                         {"name": "macos-arm64", "conclusion": "success"}]})
        return json.dumps({"path": ".github/workflows/installers.yml", "head_branch": "main",
                           "status": "completed", "created_at": "2026-12-07T00:00:00Z",
                           "head_sha": "abc", "conclusion": "failure"})
    monkeypatch.setitem(main.__globals__, "ROOT", tmp_path)
    monkeypatch.setitem(main.__globals__, "gh", github)
    monkeypatch.setattr(sys, "argv", [str(script), "--run-id", "7"])
    assert main() == 1
    assert (tmp_path / "artifacts/20261207T000000Z/Horizon-macos-arm64.pkg").read_bytes() == b"installer"

def test_repeat_and_same_second_collision(tmp_path):
    import runpy
    from concurrent.futures import ThreadPoolExecutor
    source = Path(__file__).resolve().parents[2] / "scripts/download_installers.py"
    reserve = runpy.run_path(str(source))["destination"]
    root = tmp_path / "artifacts"
    staging = tmp_path / "tmp"
    staging.mkdir()
    stamp = "20261207T000000Z"
    assert reserve(root, stamp, 41, staging) == root / stamp
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda run: reserve(root, stamp, run, staging), [42, 41, 42, 43]))
    assert [p.name for p in results] == [stamp + "-42", stamp, stamp + "-42", stamp + "-43"]
