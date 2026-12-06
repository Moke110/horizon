"""Cache and persist one original file for each Archive document."""

import hashlib
import os
import re
import stat
import tempfile
import uuid
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urljoin

from hostrun.workspace_home import source_home
from hostrun.agent_service import CommandError
from library.locations import archive_execute
from hostrun.layout import archive_for_runtime
from hostrun.library_tags import new_test_tags
from information_sources.public_fetch import fetch_public, public_address

MAX_SOURCE_BYTES = 10 * 1024 * 1024
EXTENSIONS = {
    "text/plain": "txt", "application/pdf": "pdf", "text/html": "html", "application/xhtml+xml": "xhtml",
    "image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp",
    "image/bmp": "bmp", "image/tiff": "tiff", "image/avif": "avif", "image/svg+xml": "svg",
}
MEDIA_TYPES = {suffix: media_type for media_type, suffix in EXTENSIONS.items()}
DOCUMENT_ID = re.compile(r"d-[0-9a-f]{32}")
SHA256 = re.compile(r"[0-9a-f]{64}")


def address_accessible(url):
    try:
        for _ in range(5):
            status, headers, _ = fetch_public(url, {}, headers_only=True, timeout=5)
            location = next((v for k, v in headers.items() if k.lower() == "location"), None)
            if status in (301, 302, 303, 307, 308) and location:
                url = urljoin(url, location)
                continue
            return 200 <= status < 300
    except (OSError, ValueError, HTTPException):
        pass
    return False


def fetch_original(url):
    try:
        for _ in range(5):
            public_address(url)
            status, headers, data = fetch_public(
                url, {"Accept": ", ".join(EXTENSIONS)}, byte_limit=MAX_SOURCE_BYTES,
            )
            headers = {key.lower(): value for key, value in headers.items()}
            if status in (301, 302, 303, 307, 308) and headers.get("location"):
                url = urljoin(url, headers["location"])
                continue
            if status == 200:
                media_type = headers.get("content-type", "").split(";")[0].strip().lower()
                if media_type in EXTENSIONS and data:
                    return data, media_type
            break
    except (OSError, ValueError, HTTPException):
        pass
    raise CommandError("source_unavailable", "无法下载公开的源文档")


class ArchiveDocuments:
    def __init__(self, home, connect, locations=None):
        self.home = source_home(home)
        self.connect = connect
        self.locations = locations

    @staticmethod
    def initialize(db):
        archive_execute(db, "CREATE TABLE IF NOT EXISTS {archive}.library_source_cache (file_id TEXT PRIMARY KEY, original BLOB NOT NULL)")

    def cache_original(self, data, media_type):
        extension = EXTENSIONS.get(media_type) if isinstance(media_type, str) else None
        if not extension or not isinstance(data, bytes) or not 0 < len(data) <= MAX_SOURCE_BYTES:
            raise CommandError("invalid_document", "请选择不超过 10 MiB 的 PDF、图片或 HTML 源文件")
        digest = hashlib.sha256(data).hexdigest()
        file_id = f"{digest}.{extension}"
        with self.connect() as db:
            self.initialize(db)
            archive_execute(db, "INSERT OR IGNORE INTO {archive}.library_source_cache VALUES(?,?)", (file_id, data))
        return {"file_id": file_id, "sha256": digest, "media_type": media_type, "byte_length": len(data)}

    def cache_local_file(self, file_path, *, expected_hash=None):
        if not isinstance(file_path, (str, Path)) or not str(file_path).strip():
            raise CommandError("invalid_document", "需要可读取的本地原件")
        path = Path(file_path)
        if not path.is_absolute() or str(path).startswith(("//", "\\\\")):
            raise CommandError("invalid_document", "需要本地文件的绝对路径")
        suffix = path.suffix[1:].lower()
        extension = {"htm": "html", "jpeg": "jpg", "tif": "tiff"}.get(suffix, suffix)
        media_type = MEDIA_TYPES.get(extension)
        if not media_type:
            raise CommandError("invalid_document", "请选择支持的 PDF、图片或 HTML 源文件")
        try:
            if not path.is_file():
                raise OSError("not a regular file")
            with path.open("rb") as source:
                info = os.fstat(source.fileno())
                if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_SOURCE_BYTES:
                    raise OSError("invalid source size")
                data = source.read(MAX_SOURCE_BYTES + 1)
                if len(data) != info.st_size:
                    raise OSError("source size changed")
        except (OSError, ValueError) as error:
            raise CommandError("invalid_document", "原件不可读取或超过 10 MiB，请重新选择") from error
        if expected_hash is not None and hashlib.sha256(data).hexdigest() != expected_hash:
            raise CommandError("invalid_document", "原件已变更，请重新选择")
        return self.cache_original(data, media_type)

    def download(self, url):
        return self.cache_original(*fetch_original(url))

    @staticmethod
    def _text(command, field, limit, *, optional=False):
        value = command.get(field)
        if value is None and optional:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise CommandError("invalid_document", "需要有效的文档标题、简介或学术引用")
        return value.strip()

    def original_directory(self, kind):
        if self.locations is not None:
            return self.locations.path("archive") / "originals" / kind
        archive = archive_for_runtime(self.home)
        return (archive or self.home / "archive") / "originals" / kind

    def prepare(self, db, command, *, publish):
        if set(command) - {"operation_id", "title", "summary", "source_files", "citation", "source_address", "test_data", "judgment", "local_path", "source_kind", "content"}:
            raise CommandError("invalid_document", "文档登记包含未知字段")
        files = command.get("source_files")
        if not isinstance(files, list) or len(files) != 1:
            raise CommandError("invalid_document", "首次登记需要恰好一份源文件")
        digest, media_type, original = self._cached_original(db, files[0])
        identity = f"horizon:archive-document:{digest}:{command['operation_id']}"
        source_id = "d-" + uuid.uuid5(uuid.NAMESPACE_URL, identity).hex
        path = self.managed_path(source_id, media_type)
        record = self._record(command, source_id, digest, media_type, str(path))
        if "local_path" in command or "source_kind" in command:
            judgment = command.get("judgment", "trusted")
            if judgment not in ("trusted", "questionable", "retired"):
                raise CommandError("invalid_document", "请选择有效的资料状态")
            record["judgment"] = judgment
            if "local_path" in command:
                record.update(local_path=command["local_path"], storage_status="managed")
            else:
                record.update(source_kind=command["source_kind"], content=command["content"])
                if command["source_kind"] == "web":
                    record["url"] = command["content"]
        if publish:
            self.publish(path, original, digest)
        return {**record, **new_test_tags(command)}

    def restore(self, db, command, record, *, publish):
        if set(command) - {"operation_id", "source_id", "expected_version", "file_id", "local_path"}:
            raise CommandError("invalid_document", "文档恢复包含未知字段")
        digest, media_type, original = self._cached_original(db, command.get("file_id"))
        if digest != record["sha256"]:
            raise CommandError("hash_mismatch", "所选文件的 SHA-256 与原文不一致")
        media_type = record["media_type"] or media_type
        path = self.managed_path(record["source_id"], media_type)
        if command.get("local_path"):
            candidate = Path(command["local_path"])
            if not candidate.is_absolute() or str(candidate).startswith(("//", chr(92) * 2)):
                raise CommandError("invalid_document", "需要本地文件的绝对路径")
            self.read_file(candidate, digest)
            if publish:
                self.publish(path, original, digest)
            return {**record, "local_path": str(candidate), "storage_status": "managed", "file_path": str(path),
                    "media_type": media_type, "version": record["version"] + 1}
        if publish:
            self.publish(path, original, digest)
        if str(path) == record["file_path"] and media_type == record["media_type"]:
            return record
        return {**record, "media_type": media_type, "file_path": str(path), "version": record["version"] + 1}

    def _cached_original(self, db, file_id):
        match = re.fullmatch(r"([0-9a-f]{64})\.([a-z]+)", file_id) if isinstance(file_id, str) else None
        if not match or match[2] not in MEDIA_TYPES:
            raise CommandError("invalid_document", "需要已缓存的源文档")
        digest, extension = match.groups()
        self.initialize(db)
        cached = archive_execute(db, "SELECT original FROM {archive}.library_source_cache WHERE file_id=?", (file_id,)).fetchone()
        if cached is None or hashlib.sha256(cached[0]).hexdigest() != digest:
            raise CommandError("source_unavailable", "缓存中的源文档不可用或已更改")
        return digest, MEDIA_TYPES[extension], cached[0]

    def _record(self, fields, source_id, digest, media_type, file_path):
        summary = self._text(fields, "summary", 2000)
        return {
            "source_id": source_id, "horizon_id": "m-" + source_id, "version": 1, "status": "active", "title": self._text(fields, "title", 500),
            "summary": summary, "label": summary, "source_address": self._text(fields, "source_address", 2000, optional=True),
            "media_type": media_type, "sha256": digest, "file_path": file_path, "material_id": None, "url": None,
        }

    def managed_path(self, source_id, media_type):
        return self.original_directory("documents") / f"{source_id}.{EXTENSIONS[media_type]}"

    def purge_original(self, record):
        identity = record["source_id"]
        media_type = record.get("media_type")
        if DOCUMENT_ID.fullmatch(identity) and media_type in EXTENSIONS:
            path = self.managed_path(identity, media_type)
            if not record.get("local_path") or path.resolve() != Path(record["local_path"]).resolve():
                path.unlink(missing_ok=True)

    def publish(self, path, data, digest):
        self._publish(path, data, digest)

    def upgrade_local(self, db, record):
        """Publish and verify the original before switching a historical reference."""
        digest = record["sha256"]
        media_type = record.get("media_type")
        if media_type not in EXTENSIONS or not DOCUMENT_ID.fullmatch(record["source_id"]):
            return {**record, "storage_status": "pending"}
        target = self.managed_path(record["source_id"], media_type)
        try:
            if target.exists():
                self.read_file(target, digest)
            else:
                try:
                    _, _, data = self._cached_original(db, f"{digest}.{EXTENSIONS[media_type]}")
                except CommandError:
                    source = Path(record["local_path"])
                    if not source.is_absolute() or str(source).startswith(("//", chr(92) * 2)):
                        raise CommandError("source_unavailable", "原件不可用")
                    data = self.read_file(source, digest)
                self.publish(target, data, digest)
        except CommandError:
            return {**record, "storage_status": "pending"}
        return {**record, "file_path": str(target), "storage_status": "managed"}

    def read(self, record):
        if record["file_path"] is None:
            raise CommandError("source_unavailable", "原文不可用")
        path = self.managed_path(record["source_id"], record["media_type"])
        return self.read_file(path, record["sha256"])

    def read_file(self, path, digest):
        return self._read(path, digest)

    @staticmethod
    def _read(path, digest):
        try:
            if path.absolute() != path.resolve(strict=True):
                raise OSError("Linked document")
            with path.open("rb") as source:
                data = source.read(MAX_SOURCE_BYTES + 1)
        except OSError as error:
            raise CommandError("source_unavailable", "原文不可用或已更改") from error
        if len(data) > MAX_SOURCE_BYTES or hashlib.sha256(data).hexdigest() != digest:
            raise CommandError("source_unavailable", "原文不可用或已更改")
        return data

    @classmethod
    def _publish(cls, path, data, digest):
        try:
            if path.parent.absolute() != path.parent.resolve():
                raise OSError("Linked document directory")
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.parent.absolute() != path.parent.resolve(strict=True):
                raise OSError("Linked document directory")
            descriptor, filename = tempfile.mkstemp(dir=path.parent, prefix=".pending-")
            temporary_path = Path(filename)
            try:
                with os.fdopen(descriptor, "wb") as temporary:
                    temporary.write(data)
                    temporary.flush()
                    os.fsync(temporary.fileno())
                try:
                    os.link(temporary_path, path, follow_symlinks=False)
                except FileExistsError:
                    pass
            finally:
                temporary_path.unlink(missing_ok=True)
            cls._read(path, digest)
        except OSError as error:
            raise CommandError("source_unavailable", "无法保存源文档") from error
