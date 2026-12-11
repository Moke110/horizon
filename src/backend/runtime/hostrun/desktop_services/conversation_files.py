"""Snapshot user-selected conversation files for durable turns and retries."""
import base64
import hashlib
import json
from pathlib import Path
from uuid import UUID

from common import write_json
from hostrun.agent_service import CommandError


def stage(home, files):
    if not isinstance(files, list) or not 1 <= len(files) <= 32:
        raise CommandError("invalid_attachment", "一次最多可选 32 个文件")
    result = []
    total = 0
    for file in files:
        path = Path(file["path"])
        data = base64.b64decode(file["data"], validate=True)
        total += len(data)
        if not path.is_absolute() or not data or total > 24 * 1024 * 1024:
            raise CommandError("invalid_attachment", "请选择总计不超过 24 MiB 的本地文件")
        entry = dict(name=path.name, id=str(UUID(file["id"])), path=str(path), mime=file["mime"])
        if entry["mime"].startswith("image/"):
            entry["data"] = file["data"]
        elif entry["mime"] == "application/pdf":
            from pdf_ingest.pages import inspect_pdf
            try:
                entry['pdf'] = inspect_pdf(data, home)
            except ValueError as error:
                raise CommandError("invalid_attachment", str(error)) from error
            entry['text'] = f"PDF attachment:{entry['id']} ({entry['name']}); use pdf_inspect and pdf_read_pages."
        else:
            entry["text"] = data.decode("utf-8-sig",errors="replace")
        result.append(entry)
    digest = hashlib.sha256(json.dumps(result, ensure_ascii=False).encode()).hexdigest()
    directory = Path(home) / "agent" / "attachments"
    directory.mkdir(parents=True, exist_ok=True)
    write_json(directory / (digest + ".json"), result)
    return digest
