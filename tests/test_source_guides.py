"""The two public Windows guides use the checkout build entry points."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_both_guides_build_and_start_the_source_checkout():
    for filename in ("README.md", "README.zh-CN.md"):
        guide = (ROOT / filename).read_text(encoding="utf8")
        for package in ("harness/base", "electron"):
            assert f"npm ci --prefix {package}" in guide
            assert f"npm --prefix {package} run build" in guide
            assert (ROOT / package / "package-lock.json").is_file()
        assert r".\Horizon.cmd" in guide
        assert (ROOT / "Horizon.cmd").is_file()
