"""Git identity of a source checkout, using its existing local record."""
from pathlib import Path
from common import now, read_json, write_json

SCHEMA_VERSION = 1
SOURCE_DISTRIBUTION = "source"
SOURCE_REQUIRES = {}
LOCK_REL = Path(".horizon") / "dist.lock.json"


def lock_path(code: str | Path) -> Path:
    return Path(code).expanduser().resolve() / LOCK_REL


def read_lock(code: str | Path) -> dict | None:
    """Read the install lock, or ``None`` when absent/unreadable."""
    try:
        lock = read_json(lock_path(code))
    except (OSError, ValueError):
        return None
    return lock if isinstance(lock, dict) else None


def write_lock(code: str | Path, lock: dict) -> Path:
    """Write the install lock directly; never route it through ``save_config``.

    ``base.save_config`` redacts any key containing ``code``/``key``; a lock has
    no secret but must keep its literal field names and digests.
    """
    path = lock_path(code)
    write_json(path, lock)
    return path


def source_lock(
    *,
    commit: str,
    dirty: bool,
    source_url: str,
    installed_at: str | None = None,
) -> dict:
    """The truthful lock for a source installation (#97).

    It records only evidence a source checkout has: the git commit, whether the
    checkout was dirty, the repository URL, the install time and the skill
    pointer digest.  Package-only fields (version, channel, artifact/manifest
    digests, file count) are deliberately absent; a source install never
    pretends to be a distribution package.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "distribution": SOURCE_DISTRIBUTION,
        "commit": str(commit or ""),
        "dirty": bool(dirty),
        "source_url": str(source_url or ""),
        "installed_at": str(installed_at or now()),
        "requires": dict(SOURCE_REQUIRES),
    }


def write_source_lock(
    code: str | Path,
    *,
    commit: str,
    dirty: bool,
    source_url: str,
    installed_at: str | None = None,
) -> dict:
    """Write (or refresh) a source install lock for the code directory.

    A package installation is never overwritten by a source install: the
    returned payload is skipped instead.  Re-running the workspace install
    keeps the original ``installed_at`` and any digest a skill registration
    already recorded, so the lock stays idempotent and truthful.
    """
    code_path = Path(code).expanduser().resolve()
    existing = read_lock(code_path)
    if existing is not None and existing.get("distribution") != SOURCE_DISTRIBUTION:
        return {
            "ok": False,
            "skipped": True,
            "reason": "package_install",
            "distribution": existing.get("distribution"),
            "lock": str(lock_path(code_path)),
            "note": "当前代码目录是发行包安装；未用源码安装锁覆盖它",
        }
    previous = existing or {}
    lock = source_lock(
        commit=commit,
        dirty=dirty,
        source_url=source_url,
        installed_at=installed_at
        or str(previous.get("installed_at") or "")
        or now(),
    )
    path = write_lock(code_path, lock)
    return {
        "ok": True,
        "skipped": False,
        "distribution": SOURCE_DISTRIBUTION,
        "commit": lock["commit"],
        "dirty": lock["dirty"],
        "source_url": lock["source_url"],
        "installed_at": lock["installed_at"],
        "lock": str(path),
    }
