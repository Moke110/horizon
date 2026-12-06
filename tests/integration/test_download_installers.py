import subprocess
import sys
from pathlib import Path


def test_existing_run_download_is_available():
    script = Path(__file__).resolve().parents[2] / "scripts" / "download_installers.py"
    result = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "--run-id" in result.stdout
