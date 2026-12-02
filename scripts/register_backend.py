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
    (site_packages / "horizon_checkout.pth").write_text(
        "".join(f"{path}\n" for path in source_paths), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
