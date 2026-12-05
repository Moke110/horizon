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


def check_workspace_home(workspace, home):
    """Refuse a workspace whose reserved data directory aliases the user directory."""
    from hostrun.agent_service import CommandError

    if (Path(workspace) / ".horizon").resolve() == Path(home).resolve():
        raise CommandError("invalid_workspace", "工作区数据目录与 Horizon 应用数据目录重合。请选择其他工作区。")
