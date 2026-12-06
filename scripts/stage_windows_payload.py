"""Stage first-party runtime files, compiled assets and locked production packages."""
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "tmp/package"
PI = Path("src/agent/pi")
DESKTOP = Path("src/desktop")


def tracked(*paths):
    output = subprocess.check_output(["git", "ls-files", "-z", "--", *paths], cwd=ROOT)
    return [Path(name.decode()) for name in output.split(b"\0") if name]


def stage(app):
    def copy(source, destination=None):
        target = app / (destination or source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / source, target)

    for path in tracked("LICENSE", "requirements.txt", "contracts", "src/backend",
                        "src/agent/characters", "src/agent/skills", "scripts/licenses"):
        if path.name != "AGENTS.md":
            copy(path)
    for path in tracked(str(PI / "src/*.ts")):
        copy(PI / "dist" / path.relative_to(PI / "src").with_suffix(".js"))
    copy(PI / "package.json")
    copy(PI / "package-lock.json")
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise RuntimeError("npm is required to stage Pi's locked dependencies")
    subprocess.run([npm, "ci", "--omit=dev", "--no-audit", "--no-fund"], cwd=app / PI, check=True)
    lark = app / PI / "node_modules/@larksuite/cli"
    if not (lark / "bin/lark-cli.exe").is_file():
        subprocess.run(["node", "scripts/install.js"], cwd=lark, check=True)

    copy(DESKTOP / "package.json")
    dist = DESKTOP / "dist"
    for name in ("app.css", "app.js", "index.html", "main.cjs", "preload.cjs",
                 "pdf.mjs", "pdf.worker.mjs", "PDFjs-LICENSE"):
        copy(dist / name)
    for source, directory in ((DESKTOP / "assets", "assets"),
                              (DESKTOP / "src/renderer/icons", "icons")):
        for path in tracked(str(source)):
            if path.name != "AGENTS.md":
                copy(dist / directory / path.relative_to(source))
    for directory in ("standard_fonts", "cmaps"):
        shutil.copytree(ROOT / DESKTOP / "node_modules/pdfjs-dist" / directory,
                        app / dist / directory)
    electron = DESKTOP / "node_modules/electron/dist"
    shutil.copytree(ROOT / electron, app / electron)
    for path in (PI / "dist/main.js", electron / "electron.exe", dist / "assets/horizon.ico"):
        if not (app / path).is_file():
            raise RuntimeError(f"Required runtime file missing: {path}")


def main():
    PACKAGE.mkdir(parents=True, exist_ok=True)
    destination = PACKAGE / "app"
    if destination.exists():
        raise SystemExit(f"Choose a clean staging run: {destination} already exists")
    with tempfile.TemporaryDirectory(dir=PACKAGE) as temporary:
        app = Path(temporary) / "app"
        stage(app)
        app.rename(destination)


if __name__ == "__main__":
    main()
