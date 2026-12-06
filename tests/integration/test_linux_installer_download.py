import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("windows_result", ["failure", "success"])
def test_linux_package_downloads_after_windows_failure(tmp_path, monkeypatch, windows_result):
    source = Path(__file__).resolve().parents[2] / "scripts" / "download_installers.py"
    script = tmp_path / "scripts" / source.name
    script.parent.mkdir()
    script.write_bytes(source.read_bytes())

    def github(command, **kwargs):
        if command[1:3] == ["run", "download"]:
            assert command[3] == "42"
            if command[command.index("--name") + 1] == "windows-x64":
                raise subprocess.CalledProcessError(1, command)
            (Path(command[-1]) / "Horizon-linux-amd64.deb").write_bytes(b"DEB")
            return ""
        if command[-1].endswith("/jobs"):
            return json.dumps({"jobs": [
                {"name": "windows-x64", "conclusion": windows_result},
                {"name": "linux-amd64", "conclusion": "success"},
            ]})
        return json.dumps({"path": ".github/workflows/installers.yml", "head_branch": "main",
                           "head_sha": "abc", "status": "completed", "conclusion": "failure",
                           "created_at": "2026-12-07T00:00:00Z"})

    monkeypatch.setattr(subprocess, "check_output", github)
    monkeypatch.setattr(sys, "argv", [str(script), "--run-id", "42"])
    with pytest.raises(SystemExit) as result:
        runpy.run_path(str(script), run_name="__main__")
    assert result.value.code == 1
    assert (tmp_path / "artifacts/20261207T000000Z/Horizon-linux-amd64.deb").read_bytes() == b"DEB"
