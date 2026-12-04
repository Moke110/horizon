"""Retire verified records from the legacy Feishu feedback tables."""
from datetime import datetime
import json
import re

from common import stable_id
from hostrun.base import HostRunError, base_client, base_config
from library.base import LibraryBaseError


FIELDS = {
    "questions": {"问题 ID", "推送 ID", "类型", "状态", "提议快照", "创建时间"},
    "submissions": {"反馈 ID", "问题 ID", "答案", "处理状态", "提交时间"},
    "corrections": {"更正 ID", "问题 ID", "原因", "状态", "提交时间"},
}
QUESTION_STATES = {"待回答", "当前", "已提交", "已处理", "已丢弃", "失败"}
SUBMISSION_STATES = {"待处理", "已处理", "过期", "忽略"}
VERDICTS = {"irrelevant", "ok", "great"}
DECISIONS = {"agree_all", "reject_all", "adopt", "keep_previous"}


def _is_stamp(value):
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except (TypeError, ValueError):
        return False


def _json(value, expected):
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return None
    return parsed if isinstance(parsed, expected) else None


def _question(fields):
    if (fields.get("状态") not in QUESTION_STATES or not _is_stamp(fields.get("创建时间"))
            or _json(fields.get("提议快照"), list) is None):
        return False
    identity = str(fields.get("问题 ID") or "")
    push = fields.get("推送 ID")
    kind = fields.get("类型")
    if kind == "correction":
        return not push and re.fullmatch(r"q_fix_fix_[a-f0-9]{8}", identity) is not None
    if kind == "proposition_review":
        return re.fullmatch(r"q_review_[a-z0-9_]+_\d{2,}", identity) is not None
    if not isinstance(push, str) or not push:
        return False
    key = re.sub(r"[^a-z0-9_]+", "_", push.lower()).strip("_") or "x"
    if kind == "rating":
        return identity == f"q_{key}_rating"
    prefix = {"card_update": "card", "proposition_update": "prop"}.get(kind)
    return prefix is not None and re.fullmatch(rf"q_{key}_{prefix}_[a-z0-9_]+", identity) is not None


def _submission(fields, questions):
    if fields.get("处理状态") not in SUBMISSION_STATES or not _is_stamp(fields.get("提交时间")):
        return False
    answer = _json(fields.get("答案"), dict)
    if answer is None:
        return False
    verdict = answer.get("verdict") or ""
    decision = answer.get("decision") or ""
    comment = answer.get("comment") or ""
    if not all(isinstance(value, str) for value in (verdict, decision, comment)):
        return False
    if not ((verdict in VERDICTS and not decision) or (decision in DECISIONS and not verdict)):
        return False
    question = fields.get("问题 ID")
    if not isinstance(question, str) or not re.fullmatch(r"q_[a-z0-9_]+", question):
        return False
    identity = fields.get("反馈 ID")
    if not identity:
        return question in questions
    answer_hash = stable_id("s", question, "|".join((verdict, decision, comment)))
    return re.fullmatch(rf"fb_\d{{2,}}_{answer_hash}", str(identity)) is not None


def _correction(fields):
    stamp = fields.get("提交时间")
    question = fields.get("问题 ID")
    reason = fields.get("原因")
    return (isinstance(question, str) and re.fullmatch(r"q_[a-z0-9_]+", question) is not None
            and isinstance(reason, str) and bool(reason.strip()) and _is_stamp(stamp)
            and fields.get("更正 ID") == stable_id("fix", question, stamp))


def retire_remote_feedback(home, *, apply=False, offline=False):
    """Preview or delete rows with a retired workflow identity and matching shape."""
    configured = base_config(home).get("tables") or {}
    keys = [key for key in FIELDS if configured.get(key)]
    for key in keys:
        if any(table == configured[key] and name != key for name, table in configured.items()):
            raise HostRunError(f"Legacy feedback table {key} is shared with another configured table")
    if not keys:
        return {"ok": True, "dry_run": not apply, "matched": {}, "deleted": {}, "preserved": {}, "missing": []}

    client = base_client(home, offline=offline)
    try:
        existing = {table["id"] for table in client.list_tables()}
        tables = {key: configured[key] for key in keys if configured[key] in existing}
        for key, table in tables.items():
            if not FIELDS[key].issubset(client.field_names(table)):
                raise HostRunError(f"Configured legacy feedback table {key} does not match its retired schema")
        rows = {key: client.list(table) for key, table in tables.items()}
        questions = {row["fields"]["问题 ID"] for row in rows.get("questions", ()) if _question(row["fields"])}
        rules = {
            "questions": _question,
            "submissions": lambda fields: _submission(fields, questions),
            "corrections": _correction,
        }
        matched = {
            key: [row["record_id"] for row in records if rules[key](row["fields"])]
            for key, records in rows.items()
        }
        deleted = dict.fromkeys(tables, 0)
        if apply:
            # Keep question provenance available if a dependent record deletion has to be retried.
            for key in ("submissions", "corrections", "questions"):
                ids = matched.get(key, [])
                if not ids:
                    continue
                for start in range(0, len(ids), 100):
                    client.delete(tables[key], ids[start:start + 100])
                remaining = {row["record_id"] for row in client.list(tables[key])}
                deleted[key] = len(set(ids) - remaining)
                if deleted[key] != len(ids):
                    raise HostRunError(f"Legacy feedback deletion could not be verified for {key}; rerun to reconcile")
    except (LibraryBaseError, OSError) as error:
        raise HostRunError("Could not inspect or retire legacy Feishu feedback; check access then rerun") from error

    return {
        "ok": True,
        "dry_run": not apply,
        "matched": {key: len(ids) for key, ids in matched.items()},
        "deleted": deleted,
        "preserved": {key: len(records) - len(matched[key]) for key, records in rows.items()},
        "missing": [key for key in keys if key not in tables],
    }
