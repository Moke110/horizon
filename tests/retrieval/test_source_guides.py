"""The two public Windows guides use the checkout build entry points."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_both_guides_build_and_start_the_source_checkout():
    for filename in ("README.md", "README.zh-CN.md"):
        guide = (ROOT / filename).read_text(encoding="utf8")
        for package in ("src/agent/pi", "src/desktop"):
            assert f"npm ci --prefix {package}" in guide
            assert f"npm --prefix {package} run build" in guide
            assert (ROOT / package / "package-lock.json").is_file()
        assert r".\Horizon.cmd" in guide
        assert (ROOT / "Horizon.cmd").is_file()

def test_windows_launcher_supplies_lexical_archive_paths(tmp_path):
    import json
    import os
    import shutil
    import subprocess
    import sys

    import pytest

    if os.name != 'nt':
        pytest.skip('Windows checkout launcher')
    checkout = tmp_path / 'checkout'
    scripts = checkout / '.venv' / 'Scripts'
    scripts.mkdir(parents=True)
    shutil.copyfile(ROOT / 'Horizon.cmd', checkout / 'Horizon.cmd')
    shutil.copyfile(sys.executable, scripts / 'python.exe')
    (scripts.parent / 'pyvenv.cfg').write_text(f'home = {sys.base_prefix}\n', encoding='utf-8')
    probe = checkout / 'hostrun'
    probe.mkdir()
    (probe / '__init__.py').touch()
    (probe / 'cli.py').write_text(
        'import json, os, sys\nprint(json.dumps([sys.argv[1:], os.getenv("HORIZON_ARCHIVE")]))\n',
        encoding='utf-8',
    )
    custom = tmp_path / 'explicit & separate archive'
    for override, expected in [(None, None),
                               (str(custom), custom), ('relative archive', tmp_path / 'relative archive')]:
        env = dict(os.environ)
        env.pop('HORIZON_ARCHIVE', None)
        if override is not None:
            env['HORIZON_ARCHIVE'] = override
        completed = subprocess.run([str(checkout / 'Horizon.cmd'), 'status'], cwd=tmp_path,
                                   env=env, capture_output=True, text=True, check=True)
        args, archive = json.loads(completed.stdout)
        if expected is None:
            assert archive is None
            assert '--archive' not in args
            assert not (checkout.parent / 'horizon-archive').exists()
        else:
            assert archive == str(expected)
            assert args[args.index('--archive') + 1] == archive
            assert not expected.exists()
