"""Register the Horizon source checkout with its Python virtual environment."""

from pathlib import Path
import sys
import sysconfig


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
    (site_packages / "horizon_checkout.pth").write_text(
        f"import sys; sys.path.extend({registered})\n", encoding="ascii"
    )


if __name__ == "__main__":
    main()
