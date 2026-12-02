"""Workspace checkout provenance through the source CLI."""
import json
from datetime import datetime
from pathlib import Path
from tests.conftest import cli_locations
from hostrun import cli, source_record as dist, workspace

REPO_URL = "https://github.com/Moke110/horizon.git"


def _seed_checkout(repo: Path) -> Path:
    """A source checkout with the files installation must read."""
    (repo / ".git").mkdir(parents=True)
    for rel in (
        "src/backend/common.py",
        "requirements.txt",
        "contracts/README.md",
        "src/agent/skills/horizon-run/SKILL.md",
        "src/agent/skills/horizon-run/references/installation.md",
        "src/agent/skills/horizon-run/references/workflow.md",
    ):
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"# {rel}\n", encoding="utf-8")
    return repo


def _acquire_result(workspace_root: Path, repo: Path, home: Path, *, commit="abc123", dirty=False) -> dict:
    return {
        "schema_version": 1,
        "ok": True,
        "dry_run": False,
        "action": "reuse",
        "layout_valid": True,
        "root": str(workspace_root),
        "repo": str(repo),
        "home": str(home),
        "repo_url": REPO_URL,
        "origin": REPO_URL,
        "commit": commit,
        "dirty": dirty,
        "data_root_created": False,
        "data_root_entries": 0,
        "recovered_partial_clone": None,
        "existing": {"state": "reusable"},
    }


def _source_lock(**overrides) -> dict:
    lock = {
        "schema_version": 1,
        "distribution": "source",
        "commit": "abc123",
        "dirty": False,
        "source_url": REPO_URL,
        "installed_at": "2026-10-31T10:00:00+08:00",
        "requires": {},
    }
    lock.update(overrides)
    return lock


def _cli(capsys, home: Path, *args: str):
    exit_code = cli.main([*cli_locations(home), *args])
    captured = capsys.readouterr()
    raw = captured.out.strip() or captured.err.strip()
    return exit_code, json.loads(raw), captured


def test_workspace_install_records_a_truthful_source_lock(tmp_path, capsys, monkeypatch):
    workspace_root = tmp_path / "ws"
    repo = _seed_checkout(workspace_root / "horizon")
    home = workspace_root / "horizon-archive"
    home.mkdir(parents=True)
    result = _acquire_result(workspace_root, repo, home)
    monkeypatch.setattr(cli.workspace_mod, "acquire", lambda *a, **k: result)
    cli_home = tmp_path / "cli-code" / ".horizon"

    exit_code, payload, captured = _cli(
        capsys, cli_home, "install", "workspace", "--root", str(workspace_root)
    )

    assert exit_code == 0
    assert "Traceback" not in captured.err
    assert payload["source_lock"]["distribution"] == "source"
    lock_path = repo / ".horizon" / "dist.lock.json"
    assert payload["source_lock"]["lock"] == str(lock_path)
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    assert lock["schema_version"] == 1
    assert lock["distribution"] == "source"
    assert lock["commit"] == "abc123"
    assert lock["dirty"] is False
    assert lock["source_url"] == REPO_URL
    assert lock["requires"] == {}
    datetime.fromisoformat(lock["installed_at"])
    # A source install must never invent package evidence.
    for key in (
        "version",
        "channel",
        "artifact_sha256",
        "package_file_count",
        "manifest_sha256",
    ):
        assert key not in lock, key


def test_workspace_install_keeps_the_source_installed_at_on_a_rerun(tmp_path, capsys, monkeypatch):
    workspace_root = tmp_path / "ws"
    repo = _seed_checkout(workspace_root / "horizon")
    home = workspace_root / "horizon-archive"
    home.mkdir(parents=True)
    dist.write_lock(repo, _source_lock(installed_at="2026-01-01T00:00:00+08:00"))
    result = _acquire_result(workspace_root, repo, home, commit="def456")
    monkeypatch.setattr(cli.workspace_mod, "acquire", lambda *a, **k: result)
    cli_home = tmp_path / "cli-code" / ".horizon"

    exit_code, _, _ = _cli(
        capsys, cli_home, "install", "workspace", "--root", str(workspace_root)
    )

    assert exit_code == 0
    lock = json.loads(
        (repo / ".horizon" / "dist.lock.json").read_text(encoding="utf-8")
    )
    assert lock["commit"] == "def456"
    assert lock["installed_at"] == "2026-01-01T00:00:00+08:00"
