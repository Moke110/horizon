#!/usr/bin/env bash
set -euo pipefail

root=tmp/package/debian
app="$root/opt/horizon"
mkdir -p "$app/runtime/bin" "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/applications"
cp -a src contracts "$app/"
cp "$(command -v node)" "$app/runtime/bin/node"

# uv-managed CPython can be relocated as a complete distribution.
export UV_PYTHON_INSTALL_DIR="$PWD/tmp/package/python"
uv python install 3.13
interpreter=$(uv python find --managed-python 3.13)
cp -a "$(dirname "$(dirname "$(realpath "$interpreter")")")" "$app/runtime/python"
uv pip install --python "$app/runtime/python/bin/python3" -r requirements.txt --break-system-packages

cat > "$root/usr/bin/horizon" <<'LAUNCH'
#!/bin/sh
app=/opt/horizon
backend=$app/src/backend
export PATH="$app/runtime/bin:$app/runtime/python/bin:$PATH"
export PYTHONPATH="$backend:$backend/runtime:$backend/library_services:$backend/publishing:$backend/research"
exec "$app/runtime/python/bin/python3" -X utf8 -m hostrun.desktop --code "$app" "$@"
LAUNCH
chmod 755 "$root/usr/bin/horizon"
cat > "$root/usr/share/applications/horizon.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Horizon
Exec=/usr/bin/horizon
Terminal=false
Categories=Office;
DESKTOP
cat > "$root/DEBIAN/control" <<'CONTROL'
Package: horizon
Version: 0.1.0
Architecture: amd64
Maintainer: Horizon maintainers
Depends: libgtk-3-0, libnss3, libasound2 | libasound2t64, libgbm1, libxss1, libxtst6, libx11-xcb1, libdrm2, libxkbcommon0
Description: Horizon desktop application
CONTROL
chmod 4755 "$app/src/desktop/node_modules/electron/dist/chrome-sandbox"
dpkg-deb --root-owner-group -Zgzip --build "$root" tmp/package/Horizon-linux-amd64.deb
