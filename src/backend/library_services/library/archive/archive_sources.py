"""Archive source records and references to the existing material store."""

import json
from pathlib import Path
from urllib.parse import urlsplit

from hostrun.agent_service import CommandError
from library.locations import archive_execute
from library.archive.archive_documents import ArchiveDocuments, DOCUMENT_ID

_FIELDS = {"title", "label", "url", "material_id"}


class ArchiveSources:
    def __init__(self, connect, materials, locations=None):
        self._connect = connect
        self._materials = materials
        self.documents = ArchiveDocuments(materials.home, connect, locations)

    @staticmethod
    def _initialized(db):
        return archive_execute(db, "SELECT 1 FROM {archive}.sqlite_master WHERE name='library_archive_sources'").fetchone()

    @staticmethod
    def create_table(db):
        archive_execute(db, """CREATE TABLE {archive}.library_archive_sources(
            source_id TEXT PRIMARY KEY, record TEXT NOT NULL)""")

    def initialize(self, db):
        if self._initialized(db):
            legacy = archive_execute(db, """SELECT 1 FROM {archive}.library_archive_sources
                WHERE json_type(record, '$.citation') IS NOT NULL LIMIT 1""").fetchone()
            if legacy:
                archive_execute(db, """UPDATE {archive}.library_archive_sources
                    SET record=json_remove(json_insert(record, '$.source_address', NULL), '$.citation')
                    WHERE json_type(record, '$.citation') IS NOT NULL""")
            return
        self.create_table(db)

        rows = db.execute("SELECT result FROM library_materials ORDER BY rowid").fetchall()
        for (payload,) in rows:
            material = json.loads(payload)
            identity = material["material_id"]
            url = ((material.get("web") or {}).get("url")
                   or (material.get("academic") or {}).get("url"))
            self._save(db, {"source_id": identity, "version": 1, "title": material["title"],
                            "label": material["source"]["label"], "material_id": identity,
                            "url": url, "status": "active"})
            self._materials._bind_reference(db, material, "archive:" + identity)

    def _ensure_initialized(self, db):
        if not self._initialized(db):
            db.execute("BEGIN IMMEDIATE")
        self.initialize(db)

    def list(self):
        with self._connect() as db:
            self._ensure_initialized(db)
            rows = archive_execute(db, """SELECT record FROM {archive}.library_archive_sources
                WHERE json_extract(record, '$.status')='active' ORDER BY rowid DESC""").fetchall()
            records = [self.with_identity(self._upgrade(db, row[0])) for row in rows]
        for record in records:
            if record.get("local_path"):
                record["file_missing"] = record.get("storage_status") == "pending" or not Path(record["file_path"]).is_file()
        return records

    @staticmethod
    def with_identity(record):
        if DOCUMENT_ID.fullmatch(record["source_id"]):
            record["horizon_id"] = "m-" + record["source_id"]
        return record

    def _upgrade(self, db, payload):
        record = json.loads(payload)
        if record.get("local_path") and record.get("storage_status") != "managed":
            upgraded = self.documents.upgrade_local(db, record)
            if upgraded != record:
                updated = archive_execute(db, """UPDATE {archive}.library_archive_sources SET record=?
                    WHERE source_id=? AND record=?""", (json.dumps(upgraded, ensure_ascii=False), record["source_id"], payload))
                if not updated.rowcount:
                    return self.read_in_transaction(db, record["source_id"])
            return upgraded
        if record.get("file_path") and DOCUMENT_ID.fullmatch(record["source_id"]):
            record["file_path"] = str(self.documents.managed_path(record["source_id"], record["media_type"]))
        return record

    def view(self, source_id):
        with self._connect() as db:
            self._ensure_initialized(db)
            return self.read_in_transaction(db, source_id, upgrade=self._upgrade)

    def check_address(self, source_id):
        from library.archive.archive_documents import address_accessible

        source = self.view(source_id)
        if not source.get("url"):
            raise CommandError("invalid_document", "资料缺少网页地址")
        accessible = address_accessible(source["url"])
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = self.read_in_transaction(db, source_id)
            if current.get("url") == source["url"]:
                self._save(db, {**current, "last_accessible": accessible})
        return accessible

    def _original(self, source_id, *, token, task_id, include_pdf):
        reference = self.view(source_id)
        if DOCUMENT_ID.fullmatch(reference["source_id"]):
            original = None
            if reference["file_path"] is not None:
                try:
                    original = self.documents.read(reference)
                except CommandError as error:
                    if include_pdf or error.code != "source_unavailable":
                        raise
            return {"document": reference, "available": original is not None}, original if include_pdf else None
        material_id = reference["material_id"]
        if material_id:
            try:
                package = self._materials.get_package(material_id, token=token, task_id=task_id)
                pdf = self._materials.pdf_original(material_id, token=token) if include_pdf and package.get("pdf") else None
                return package, pdf
            except CommandError as error:
                if error.code != "not_found":
                    raise
        return {"source_url": reference["url"]}, None

    def open(self, source_id, *, token, task_id=None):
        package, _ = self._original(source_id, token=token, task_id=task_id, include_pdf=False)
        return package

    def original(self, source_id, *, token, task_id=None):
        return self._original(source_id, token=token, task_id=task_id, include_pdf=True)

    def pdf(self, source_id, *, token):
        reference = self.view(source_id)
        if DOCUMENT_ID.fullmatch(reference["source_id"]):
            if reference["media_type"] != "application/pdf":
                raise CommandError("invalid_document", "源文档不是 PDF")
            return self.documents.read(reference)
        return self._materials.pdf_original(reference["material_id"], token=token)

    @staticmethod
    def read_in_transaction(db, source_id, *, upgrade=None):
        if not isinstance(source_id, str):
            raise CommandError("invalid_command", "需要资料库来源标识")
        if source_id.startswith("m-d-"):
            source_id = source_id[2:]
        row = archive_execute(db, "SELECT record FROM {archive}.library_archive_sources WHERE source_id=?",
                         (source_id,)).fetchone()
        if row:
            record = json.loads(row[0])
            if record["status"] == "active":
                return ArchiveSources.with_identity(upgrade(db, row[0]) if upgrade else record)
        raise CommandError("not_found", "未找到资料库来源")

    @staticmethod
    def _save(db, record):
        archive_execute(db, """INSERT INTO {archive}.library_archive_sources VALUES(?,?)
            ON CONFLICT(source_id) DO UPDATE SET record=excluded.record""",
                   (record["source_id"], json.dumps(record, ensure_ascii=False)))

    def apply(self, db, action, command, *, publish=False):
        if action == "register":
            record = self.documents.prepare(db, command, publish=publish)
            archive_execute(db, "INSERT INTO {archive}.library_archive_sources VALUES(?,?)",
                       (record["source_id"], json.dumps(record, ensure_ascii=False)))
            return record
        if action == "restore":
            identity = command.get("source_id")
            if not isinstance(identity, str) or not DOCUMENT_ID.fullmatch(identity):
                raise CommandError("invalid_document", "恢复原文需要文档 ID")
            record = self.read_in_transaction(db, identity)
            self.check_write_lock(db, identity)
            expected = command.get("expected_version")
            if type(expected) is not int or expected != record["version"]:
                raise CommandError("version_conflict", "文档条目已变更")
            restored = self.documents.restore(db, command, record, publish=publish)
            if restored != record:
                self._save(db, restored)
            return restored
        if action not in ("delete", "update"):
            raise CommandError("invalid_command", "未知的来源操作")
        allowed = {"operation_id", "schema_version", "source_id", "expected_version"}
        source_id = command.get("source_id")
        document_edit = (action == "update" and isinstance(source_id, str) and DOCUMENT_ID.fullmatch(source_id)
                         and not command.keys() & {"url", "material_id", "label"})
        if document_edit:
            allowed |= {"title", "summary", "source_address", "judgment"}
        elif action != "delete":
            allowed |= _FIELDS
        if set(command) - allowed:
            raise CommandError("invalid_command", "资料库来源包含未知字段")
        if "schema_version" in command and (
            type(command["schema_version"]) is not int or command["schema_version"] != 1
        ):
            raise CommandError("invalid_command", "不支持的资料库来源版本")
        record = self.read_in_transaction(db, command.get("source_id"))
        web_address_edit = (record.get("source_kind") == "web" and isinstance(command.get("url"), str)
                            and command.keys() & _FIELDS == {"url"})
        if action == "update" and not document_edit and not web_address_edit and (DOCUMENT_ID.fullmatch(record["source_id"]) or any(
            field in command and command[field] != record.get(field) for field in ("material_id", "url")
        )):
            raise CommandError("immutable_document", "已登记的文档不能更换原文")
        self.check_write_lock(db, record["source_id"])
        expected = command.get("expected_version")
        if type(expected) is not int or record["version"] != expected:
            raise CommandError("version_conflict", "资料库来源版本已变更")

        owner = "archive:" + record["source_id"] + ":"
        if action == "delete":
            record["status"] = "deleted"
            self._drop_references(db, owner)
        elif document_edit:
            for field, limit in (("title", 500), ("summary", 2000), ("source_address", 2000)):
                if field in command:
                    record[field] = self.documents._text(command, field, limit, optional=field == "source_address")
            record["label"] = record["summary"]
            if "judgment" in command:
                if command["judgment"] not in ("trusted", "questionable", "retired"):
                    raise CommandError("invalid_document", "Invalid material judgment")
                record["judgment"] = command["judgment"]
        else:
            record = self._validated(db, {**record, **{key: command[key] for key in _FIELDS & command.keys()}})
            material_id = record["material_id"]
            self._drop_references(db, owner)
            if material_id:
                (payload,) = db.execute("SELECT result FROM library_materials WHERE material_id=?",
                                        (material_id,)).fetchone()
                self._materials._bind_reference(db, json.loads(payload), owner[:-1])
        record["version"] += 1
        self._save(db, record)
        return record

    @staticmethod
    def check_write_lock(db, source_id):
        if db.execute("SELECT 1 FROM librarian_term_locks WHERE term_id=?",
                      ("archive:" + source_id,)).fetchone():
            raise CommandError("source_locked", "资料库来源正在等待确认")

    @staticmethod
    def _drop_references(db, owner):
        db.execute("DELETE FROM library_material_references WHERE owner_id GLOB ?", (owner + "*",))

    @staticmethod
    def _validated(db, record):
        for name, limit in (("title", 500), ("label", 2000)):
            value = record.get(name)
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise CommandError("invalid_command", "需要有效的标题和来源说明")
            record[name] = value.strip()
        material_id = record.get("material_id")
        if material_id is not None and (
            not isinstance(material_id, str)
            or not db.execute("SELECT 1 FROM library_materials WHERE material_id=?", (material_id,)).fetchone()
        ):
            raise CommandError("not_found", "未找到所引用的原文文件")
        url = record.get("url")
        if url is not None:
            try:
                if not isinstance(url, str) or len(url) > 4096 or any(c.isspace() for c in url):
                    raise ValueError("Invalid URL")
                parts = urlsplit(url)
                if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None:
                    raise ValueError("Invalid URL")
            except ValueError as error:
                raise CommandError("invalid_command", "原始来源链接须为 HTTP 或 HTTPS 地址") from error
        if not material_id and not url:
            raise CommandError("invalid_command", "需要原始来源链接或已有原文文件")
        record.update(material_id=material_id, url=url)
        return record
