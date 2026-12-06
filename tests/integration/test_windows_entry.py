import shutil
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(sys.platform != "win32" or sys.version_info[:2] != (3, 13), reason="Windows installer runtime")
def test_installed_entry_hosts_desktop_in_its_own_process(tmp_path):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    shutil.copy2(Path(sys.base_prefix) / "python313.dll", runtime)
    (runtime / "python313._pth").write_text(f"{sys.base_prefix}/Lib\n..\n", encoding="utf-8")
    package = tmp_path / "hostrun"
    package.mkdir()
    (package / "desktop.py").write_text(
        "import os, sys\nfrom pathlib import Path\n"
        "Path(sys.argv[2], 'observed').write_text(str(os.getpid()) + '\\n' + sys.executable)\n",
        encoding="utf-8",
    )
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    ROOT / "scripts/build-windows-entry.ps1", tmp_path], check=True)
    owner = subprocess.Popen([tmp_path / "Horizon.exe"], cwd=ROOT)
    try:
        assert owner.wait(timeout=30) == 0
    finally:
        if owner.poll() is None:
            owner.kill()
            owner.wait(timeout=10)
    pid, executable = (tmp_path / "observed").read_text().splitlines()
    assert int(pid) == owner.pid
    assert Path(executable) == runtime / "pythonw.exe"
