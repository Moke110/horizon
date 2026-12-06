"""Remove development payloads from the assembled Windows staging directory."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "tmp/package/app"
PI = APP / "src/agent/pi"
SITE = APP / "runtime/Lib/site-packages"
MODULES = PI / "node_modules"
EXCLUDED_DIRS = {
    "__pycache__", ".github", ".pytest_cache", ".nyc_output", "coverage",
    "__tests__", "__fixtures__", "__mocks__", "test", "tests", "example",
    "examples", "fixture", "fixtures", "benchmark", "benchmarks", "samples",
}


def excluded(path):
    name = path.name.lower()
    if path.is_dir():
        return name in EXCLUDED_DIRS or path == SITE / "bin"
    return (path in {MODULES / "protobufjs/ext/descriptor/test.js",
                     MODULES / "buffer-equal-constant-time/test.js"}
            or name in {"direct_url.json", ".package-lock.json", ".npmrc", ".yarnrc",
                     ".npmignore", ".gitignore", ".env", ".env.example",
                     "conftest.py", "tsconfig.tsbuildinfo"}
            or name.endswith((".map", ".pyc", ".pyo", ".pdb", ".tsbuildinfo"))
            or name.startswith("test_") and name.endswith(".py")
            or name.endswith(("_test.py", ".test.js", ".test.mjs", ".test.cjs",
                              ".test.ts", ".spec.js", ".spec.ts")))


def clean(directory, verify):
    for path in directory.iterdir():
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            raise RuntimeError(f"Unexpected link in package: {path.relative_to(APP)}")
        if excluded(path):
            if verify:
                raise RuntimeError(f"Development file in payload: {path.relative_to(APP)}")
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        elif path.is_dir():
            clean(path, verify)


def clean_records(verify):
    for record in SITE.glob("*.dist-info/RECORD"):
        with record.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        kept = []
        for row in rows:
            relative = Path(row[0])
            if relative.is_absolute() or ".." in relative.parts or not (SITE / relative).is_file():
                continue
            kept.append(row)
        if kept != rows:
            if verify:
                raise RuntimeError(f"Stale install record: {record.parent.name}")
            with record.open("w", encoding="utf-8", newline="") as stream:
                csv.writer(stream).writerows(kept)


def matches_upstream_wheel(file):
    if not file.is_relative_to(SITE):
        return False
    member = file.relative_to(SITE).as_posix()
    for wheel in (APP.parent / "wheels").glob("*.whl"):
        with zipfile.ZipFile(wheel) as archive:
            try:
                info = archive.getinfo(member)
            except KeyError:
                continue
            if info.file_size != file.stat().st_size:
                continue
            with archive.open(info) as source, file.open("rb") as installed:
                if hashlib.file_digest(source, "sha256").digest() == hashlib.file_digest(installed, "sha256").digest():
                    return True
    return False


def verify_build_paths():
    # Search packaged bytes without logging matched paths or file contents.
    common = subprocess.check_output(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=ROOT, text=True,
    ).strip()
    paths = {str(ROOT), str(Path(common).parent), str(Path.home())}
    for key in ("GITHUB_WORKSPACE", "RUNNER_TEMP"):
        if os.environ.get(key) and Path(os.environ[key]).is_absolute():
            paths.add(os.path.abspath(os.environ[key]))
    candidates = set()
    for path in paths:
        for spelling in (path, path.replace("\\", "/"), path.replace("\\", "\\\\")):
            for encoding in ("utf-8", "utf-16-le"):
                candidates.add(spelling.encode(encoding).lower())
    overlap = max(map(len, candidates)) - 1
    pattern = re.compile(b"|".join(map(re.escape, candidates)))
    for file in APP.rglob("*"):
        if not file.is_file():
            continue
        with file.open("rb") as stream:
            tail = b""
            while chunk := stream.read(1024 * 1024):
                data = tail + chunk.lower()
                if pattern.search(data):
                    # An upstream wheel may have been built under the same hosted
                    # runner account. Compare the complete file before accepting it.
                    if matches_upstream_wheel(file):
                        break
                    raise RuntimeError(f"Local build path embedded in {file.relative_to(APP)}")
                tail = data[-overlap:]


def probe_runtime():
    runtime = APP / "runtime"
    python = runtime / "python.exe"
    node = runtime / "node.exe"
    lark = MODULES / "@larksuite/cli/bin/lark-cli.exe"
    if not lark.is_file():
        raise RuntimeError("Lark CLI binary missing from the production npm install")
    # Reuse the integrity pins that the shipped adapter enforces at runtime.
    subprocess.run([python, "-B", "-c",
                    "from hostrun.lark_adapter import _NODE_SHA256, FILE_DIGESTS; "
                    "import sys; "
                    "sys.exit(0 if [_NODE_SHA256, FILE_DIGESTS['lark-cli.exe']] == sys.argv[1:] else 1)",
                    *[hashlib.sha256(p.read_bytes()).hexdigest() for p in (node, lark)]], check=True)
    subprocess.run([node, MODULES / "@larksuite/cli/scripts/run.js", "--version"], check=True)
    subprocess.run([node, PI / "dist/main.js", "--check"], check=True)
    subprocess.run([python, "-B", "-m", "hostrun.desktop", "--help"], check=True)
    subprocess.run([python, "-B", "-c", "import pymupdf, yaml, pypdf, trafilatura, tiktoken"], check=True)
    desktop = APP / "src/desktop"
    electron = desktop / "node_modules/electron/dist/electron.exe"
    subprocess.run([electron, "-e", "require('node:fs').accessSync(require.resolve(process.cwd()))"],
                   cwd=desktop, env={**os.environ, "ELECTRON_RUN_AS_NODE": "1"}, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if APP.resolve() != APP or not (APP / "runtime/python313._pth").is_file():
        raise SystemExit("Expected an assembled embedded runtime under tmp/package/app")
    for directory in (MODULES, SITE):
        if directory.resolve() != directory:
            raise SystemExit("Expected a physical staging directory")
        clean(directory, args.verify_only)
    clean_records(args.verify_only)
    probe_runtime()
    if args.verify_only:
        verify_build_paths()


if __name__ == "__main__":
    main()
