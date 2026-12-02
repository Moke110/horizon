"""Generate the Windows console launcher used by setup and migration.

Source checkouts pin an absolute Python interpreter. A legacy package can
still delegate to its existing wrapper during console setup.
"""

from __future__ import annotations

import json
from pathlib import Path

CONSOLE_TITLE = "horizon-console"
WRAPPER_REL = Path("bin") / "horizon.cmd"
LOCK_REL = Path(".horizon") / "dist.lock.json"


def package_mode(code: str | Path) -> bool:
    """Whether ``code`` is an installed package that carries the wrapper.

    Both facts matter: the install lock proves the directory came from a
    distribution package, and the wrapper file is what the console launcher can
    delegate to.  A source installation has neither, so it keeps the absolute
    interpreter form.
    """
    code_path = Path(code)
    try:
        lock = json.loads((code_path / LOCK_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(lock, dict) or lock.get("distribution") != "package":
        return False
    return (code_path / WRAPPER_REL).is_file()


def console_script_text(
    code: str | Path,
    archive: str | Path,
    python: str,
    *,
    package: bool = False,
) -> str:
    """The fixed double-click launcher argv (title first, ``%*`` last).

    ``package`` selects the package-install form: delegate to ``horizon.cmd``,
    which owns the bundled interpreter, instead of naming an interpreter here.
    """
    if package:
        return (
            f"title {CONSOLE_TITLE}\n"
            f'call "%~dp0horizon.cmd" --code "{Path(code)}" '
            f'--archive "{Path(archive)}" console %*\n'
        )
    return (
        f"title {CONSOLE_TITLE}\n"
        f'cd /d "{Path(code)}"\n'
        f'"{python}" -B -m hostrun.cli --code "{Path(code)}" '
        f'--archive "{Path(archive)}" console %*\n'
    )
