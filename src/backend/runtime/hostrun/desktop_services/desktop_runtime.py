"""Resolve and verify the Electron runtime used by Windows desktop launch."""
import hashlib
import os
from pathlib import Path
import sys
import shutil
import tempfile

from common import file_lock


def executable(code, *, local_app_data=None):
    source = Path(code) / 'src/desktop/node_modules/electron/dist'
    if sys.platform != 'win32' and local_app_data is None:
        name = 'Electron.app/Contents/MacOS/Electron' if sys.platform == 'darwin' else 'electron'
        if (source / name).is_file():
            return source / name
        raise RuntimeError(f'Desktop runtime missing: {source / name}; run npm ci in src/desktop/')
    if not (source / 'electron.exe').is_file():
        raise RuntimeError('Desktop runtime missing: run npm ci and npm run build in src/desktop/')
    # Chromium initializes its Windows sandbox before application JS executes.
    # Running from some workspace volumes fails even with intact binaries.
    # Copy only immutable runtime files; app code and user data stay in place.
    digest = hashlib.sha256()
    for path in sorted(source.rglob('*')):
        if path.is_file():
            digest.update(path.relative_to(source).as_posix().encode())
            with path.open('rb') as stream:
                digest.update(hashlib.file_digest(stream, 'sha256').digest())
    base = local_app_data or os.environ.get('LOCALAPPDATA')
    if not base:
        raise RuntimeError('LOCALAPPDATA is required for the Windows desktop runtime')
    root = Path(base) / 'Horizon/desktop-runtime'
    target = root / digest.hexdigest()
    # Published cache directories appear only after the complete staging copy is
    # atomically renamed. Reusing that immutable revision needs no write access.
    if (target / 'electron.exe').is_file():
        return target / 'electron.exe'
    root.mkdir(parents=True, exist_ok=True)
    with file_lock(root / 'install.lock', blocking=True):
        if not (target / 'electron.exe').is_file():
            staging = Path(tempfile.mkdtemp(prefix='install-', dir=root))
            try:
                shutil.copytree(source, staging, dirs_exist_ok=True)
                staging.rename(target)
            finally:
                if staging.exists():
                    shutil.rmtree(staging)
    return target / 'electron.exe'
