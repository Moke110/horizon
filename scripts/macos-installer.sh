#!/bin/bash
set -euo pipefail

package="$PWD/tmp/package"
app="$package/root/Horizon.app/Contents"
resources="$app/Resources"
mkdir -p "$resources/runtime/bin" "$app/MacOS"
cp -R src contracts "$resources/"
cp "$(command -v node)" "$resources/runtime/bin/node"
export UV_PYTHON_INSTALL_DIR="$package/python"
uv python install 3.13
interpreter=$(uv python find --managed-python 3.13)
python_home=$("$interpreter" -c 'import pathlib,sys; print(pathlib.Path(sys.executable).resolve().parents[1])')
cp -R "$python_home" "$resources/runtime/python"
uv pip install --python "$resources/runtime/python/bin/python3" --break-system-packages -r requirements.txt

cat > "$app/MacOS/Horizon" <<'LAUNCH'
#!/bin/bash
set -eu
root="$(cd "$(dirname "$0")/../Resources" && pwd)"
export PATH="$root/runtime/bin:$PATH"
export PYTHONPATH="$root/src/backend:$root/src/backend/runtime:$root/src/backend/library_services:$root/src/backend/publishing:$root/src/backend/research"
exec "$root/runtime/python/bin/python3" -X utf8 -m hostrun.desktop --code "$root"
LAUNCH
chmod +x "$app/MacOS/Horizon"
plutil -create xml1 "$app/Info.plist"
plutil -insert CFBundleExecutable -string Horizon "$app/Info.plist"
plutil -insert CFBundleIdentifier -string org.horizon.desktop "$app/Info.plist"
plutil -insert CFBundleName -string Horizon "$app/Info.plist"
plutil -insert CFBundlePackageType -string APPL "$app/Info.plist"
plutil -insert CFBundleVersion -string 1 "$app/Info.plist"
pkgbuild --root "$package/root" --install-location /Applications --identifier org.horizon.desktop.pkg --version 0.1.0 "$package/Horizon-macos-arm64.pkg"
