"""Immutable citation bindings and material write serialization."""
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

from common import file_lock
from hostrun.agent_service import CommandError


SCHEMA = """
CREATE TABLE IF NOT EXISTS library_material_references(
    material_id TEXT NOT NULL, owner_id TEXT NOT NULL, content_hash TEXT NOT NULL, original_hash TEXT,
    PRIMARY KEY(material_id, owner_id)
);
CREATE TABLE IF NOT EXISTS library_removed_materials(
    material_id TEXT PRIMARY KEY, confirmation TEXT NOT NULL
);
"""


@contextmanager
def material_write_lock(home):
    """Prevent GC from racing between publication and registration in any process."""
    identity = hashlib.sha256(os.path.normcase(str(home.resolve())).encode()).hexdigest()
    lock = Path(tempfile.gettempdir()) / 'horizon-material-writes' / (identity + '.lock')
    lock.parent.mkdir(parents=True, exist_ok=True)
    if not lock.exists():
        descriptor, name = tempfile.mkstemp(prefix='.lock-', dir=lock.parent)
        try:
            with os.fdopen(descriptor, 'wb') as seed:
                seed.write(b'\0')
            # Publish the initialized Windows lock byte in one operation.
            try:
                os.link(name, lock, follow_symlinks=False)
            except FileExistsError:
                pass
        finally:
            Path(name).unlink()
    if lock.is_symlink() or lock.is_junction() or lock.stat().st_size != 1:
        raise CommandError('snapshot_corrupt', 'Invalid material write lock')
    with file_lock(lock):
        yield


def serialized_material_write(method):
    @wraps(method)
    def operation(self, *args, **kwargs):
        with material_write_lock(self.home):
            return method(self, *args, **kwargs)
    return operation


def _record(db, material_id):
    row = db.execute('SELECT result FROM library_materials WHERE material_id=?', (material_id,)).fetchone()
    if row is None:
        raise CommandError('not_found', 'Unknown material')
    return json.loads(row[0])


class MaterialLifecycle:
    @serialized_material_write
    def register_reference(self, material_id, owner_id, content_hash, *, token):
        self._authorize(token)
        if not isinstance(owner_id, str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,256}', owner_id):
            raise CommandError('invalid_reference', 'A bounded stable citation owner ID is required')
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            record = _record(db, material_id)
            previous = db.execute('SELECT content_hash FROM library_material_references '
                                  'WHERE material_id=? AND owner_id=?', (material_id, owner_id)).fetchone()
            if previous and previous[0] != content_hash:
                raise CommandError('reference_conflict', 'Citation owner is already bound to a different snapshot')
            if previous:
                return dict(material_id=material_id, owner_id=owner_id, content_hash=content_hash)
            if content_hash != record['snapshot']['content_hash']:
                raise CommandError('snapshot_changed', 'Reference does not match the published snapshot')
            self._read_blob(content_hash)
            original_hash = record['snapshot'].get('original_hash')
            if original_hash and original_hash != content_hash:
                self._read_blob(original_hash)
            db.execute('INSERT INTO library_material_references VALUES(?,?,?,?)',
                       (material_id, owner_id, content_hash, original_hash))
        return dict(material_id=material_id, owner_id=owner_id, content_hash=content_hash)

    @serialized_material_write
    def resolve_reference(self, material_id, owner_id, *, token):
        self._authorize(token)
        with self._connect() as db:
            row = db.execute('SELECT content_hash FROM library_material_references '
                             'WHERE material_id=? AND owner_id=?', (material_id, owner_id)).fetchone()
            if row is None:
                raise CommandError('not_found', 'Unknown material reference')
            removed = db.execute('SELECT 1 FROM library_removed_materials WHERE material_id=?',
                                 (material_id,)).fetchone()
        return dict(material_id=material_id, owner_id=owner_id, content_hash=row[0],
                    status='removed' if removed else 'available',
                    original_text=None if removed else self._read_blob(row[0]).decode('utf8'))
