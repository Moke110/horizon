"""Verified copies and controlled reconnection of the registered Pedia root."""
from contextlib import ExitStack, contextmanager, closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
from uuid import uuid4

from common import read_json, write_json
from hostrun.agent_service import CommandError
from library.locations import DATABASE

METADATA = "pedia.json"
TRANSFER = ".horizon-root-transfer.json"
IDENTITY = re.compile(r"[0-9a-f]{32}")


def record_metadata(item):
    write_json(Path(item["path"]) / METADATA, {
        "identity": item["identity"], "name": item["name"], "visibility": item["visibility"],
    })


def root_path(locations, value, catalog):
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise CommandError("invalid_pedia_root", "请选择知识库根目录。")
    requested = Path(value)
    try:
        path = requested.resolve()
    except (OSError, RuntimeError, ValueError) as error:
        raise CommandError("invalid_pedia_root", "无法访问知识库根目录。") from error
    if path != requested or locations.home.is_relative_to(path) or any(
        path.is_relative_to(Path(item["path"])) for item in catalog["entries"]
    ):
        raise CommandError("invalid_pedia_root", "知识库根目录不能是链接，也不能与应用目录或单个知识库重合。")
    if path.exists() and not path.is_dir():
        raise CommandError("invalid_pedia_root", "请选择目录。")
    return path


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@contextmanager
def _verified_snapshot(locations, directory, expected):
    database = directory / DATABASE
    if database.resolve() != database:
        raise ValueError("linked encyclopedia database")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if (db.execute("PRAGMA journal_mode").fetchone() != ("delete",)
                or db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
                or locations._read_identity(directory, "pedia") != expected):
            raise ValueError("invalid encyclopedia identity or database")
        yield _digest(database)


def _copy(locations, item, root, expected, token):
    identity = item["identity"]
    destination = root / identity
    result = {**item, "path": str(destination)}
    if destination.exists() or destination.is_symlink():
        with _verified_snapshot(locations, destination, identity) as digest:
            if digest == expected:
                return result
            marker = destination / TRANSFER
            receipt = read_json(marker, {}) if marker.resolve() == marker else {}
            if receipt != {"token": token, "digest": digest}:
                raise CommandError("pedia_root_conflict", f"目标目录已有内容不同的知识库：{item['name']}")
        # This unchanged copy belongs to the interrupted migration. Keep it
        # out of the new catalog while refreshing from the current source.
        os.rename(destination, root / (".horizon-previous-" + uuid4().hex))
    staging = root / (".horizon-copy-" + uuid4().hex)
    staging.mkdir()
    try:
        shutil.copyfile(Path(item["path"]) / DATABASE, staging / DATABASE)
        record_metadata({**item, "path": str(staging)})
        write_json(staging / TRANSFER, {"token": token, "digest": expected})
        with _verified_snapshot(locations, staging, identity) as digest:
            if digest != expected:
                raise ValueError("copied encyclopedia contents failed verification")
        os.rename(staging, destination)
    finally:
        if staging.is_dir() and staging.resolve() == staging:
            (staging / DATABASE).unlink(missing_ok=True)
            (staging / METADATA).unlink(missing_ok=True)
            (staging / TRANSFER).unlink(missing_ok=True)
            staging.rmdir()
    return result


def migrate(locations, catalog, target):
    root = root_path(locations, target, catalog)
    try:
        root.mkdir(parents=True, exist_ok=True)
        entries = catalog["entries"]
        transfers = dict(catalog.get("root_transfers", {}))
        token = transfers.get(str(root))
        if token is None:
            token = transfers[str(root)] = uuid4().hex
            write_json(locations.pedia_settings, {**catalog, "root_transfers": transfers})
        if any(not IDENTITY.fullmatch(item["identity"]) for item in entries):
            raise ValueError("invalid encyclopedia identity")
        with ExitStack() as locks:
            digests = {
                item["identity"]: locks.enter_context(
                    _verified_snapshot(locations, Path(item["path"]), item["identity"])
                )
                for item in entries
            }
            copied = [_copy(locations, item, root, digests[item["identity"]], token) for item in entries]
            for item in copied:
                snapshot = locks.enter_context(_verified_snapshot(locations, Path(item["path"]), item["identity"]))
                if snapshot != digests[item["identity"]]:
                    raise ValueError("copied encyclopedia contents changed")
            del transfers[str(root)]
            write_json(locations.pedia_settings, {
                **catalog, "root": str(root), "entries": copied, "root_transfers": transfers,
            })
        return str(root)
    except CommandError:
        raise
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
        raise CommandError("pedia_root_migration_failed", "知识库迁移校验失败。原知识库仍可使用，可检查目标后重试。") from error


def _entry(directory, stored):
    metadata_file = directory / METADATA
    metadata = read_json(metadata_file, {}) if not metadata_file.is_symlink() else {}
    if not isinstance(metadata, dict):
        metadata = {}
    name = metadata.get("name")
    if not isinstance(name, str) or not name.strip() or metadata.get("identity") != directory.name:
        name = stored["name"] if stored else directory.name
    return {"kind": "pedia", "identity": directory.name, "path": str(directory),
            "name": name, "visibility": "private"}


def _preview(locations, catalog, root, snapshots):
    existing = {item["identity"]: item for item in catalog["entries"]}
    discovered, conflicts, proofs = [], [], []
    for child in sorted(root.iterdir()):
        if not IDENTITY.fullmatch(child.name) or not child.is_dir():
            continue
        identity = child.name
        old = existing.get(identity)
        target_digest = snapshots.enter_context(_verified_snapshot(locations, child, identity))
        target = _entry(child, old)
        discovered.append(target)
        old_digest = None
        if old and old["path"] != str(child):
            old_path = Path(old["path"])
            if (old_path / DATABASE).is_file():
                old_digest = snapshots.enter_context(_verified_snapshot(locations, old_path, identity))
                if old_digest != target_digest:
                    conflicts.append({"identity": identity, "current": old, "found": target})
        proofs.append((identity, old_digest, target_digest))
    identities = {item["identity"] for item in discovered}
    missing = [item for item in catalog["entries"] if item["identity"] not in identities]
    basis = [str(root), discovered, missing, conflicts, proofs]
    revision = hashlib.sha256(json.dumps(basis, sort_keys=True).encode("utf-8")).hexdigest()
    return {"root": str(root), "discovered": discovered, "missing": missing, "conflicts": conflicts,
            "revision": revision}


def connect(locations, catalog, target, *, revision=None, choices=None):
    root = root_path(locations, target, catalog)
    if not root.is_dir():
        raise CommandError("invalid_pedia_root", "请选择已有的知识库根目录。")
    try:
        with ExitStack() as snapshots:
            preview = _preview(locations, catalog, root, snapshots)
            if revision is None:
                return preview
            if revision != preview["revision"]:
                raise CommandError("pedia_root_changed", "目录内容已变化，请重新预览。")
            conflicts = {item["identity"]: item for item in preview["conflicts"]}
            if not isinstance(choices, dict) or set(choices) != set(conflicts) or any(
                choice not in ("current", "found") for choice in choices.values()
            ):
                raise CommandError("pedia_root_choices", "请为每个内容不同的知识库选择要使用的副本。")
            items = {item["identity"]: item for item in catalog["entries"]}
            for found in preview["discovered"]:
                identity = found["identity"]
                if choices.get(identity) != "current":
                    existing = items.get(identity)
                    items[identity] = {**found, "name": existing["name"] if existing else found["name"]}
            write_json(locations.pedia_settings, {
                **catalog, "root": str(root), "entries": list(items.values()),
                "selected": catalog["selected"] or next(iter(items), None),
            })
            return preview
    except CommandError:
        raise
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
        raise CommandError("pedia_root_invalid", "无法验证该知识库目录。原知识库仍可使用。") from error
