"""Register the Horizon source checkout with its Python virtual environment."""

import sys
import sysconfig
import tempfile
import time
from pathlib import Path


def main() -> None:
    if sys.prefix == sys.base_prefix:
        raise SystemExit("Run this script with Horizon's virtual environment interpreter.")

    checkout = Path(__file__).resolve().parents[1]
    site_packages = Path(sysconfig.get_path("purelib"))
    backend = checkout / "src" / "backend"
    source_paths = [backend, *(backend / name for name in (
        "runtime", "research", "library_services", "publishing",
    ))]
    # Python 3.11 and 3.12 decode .pth files using the locale. ASCII escapes
    # keep checkout paths with non-ASCII characters usable in those versions.
    registered = ascii([str(path) for path in source_paths])
    # Some interpreter startups process the environment's .pth files twice.
    content = (
        "import sys; "
        f"sys.path.extend(path for path in {registered} if path not in sys.path)\n"
    ).encode("ascii")
    target = site_packages / "horizon_checkout.pth"
    try:
        if target.read_bytes() == content:
            return
    except FileNotFoundError:
        pass

    # The interpreter can read the old file while this environment is reused.
    # Stage the complete replacement on the same filesystem and close its
    # handle before replacing, which Windows requires.
    stream = tempfile.NamedTemporaryFile(dir=site_packages, suffix=".tmp", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(content)
        for attempt in range(20):
            try:
                temporary.replace(target)
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.02)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
