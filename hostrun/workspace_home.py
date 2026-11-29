"""Resolve the data directory for a regular source checkout."""
import os
from pathlib import Path


def source_home(home):
    path = Path(os.path.abspath(os.path.normpath(home)))
    local = os.environ.get("LOCALAPPDATA")
    if os.name == "nt" and local:
        retired_root = Path(local) / "Horizon" / "test-instances"
        if path.resolve().is_relative_to(retired_root.resolve()) or path.is_relative_to(retired_root):
            raise ValueError("Select a regular source workspace")
    return path
