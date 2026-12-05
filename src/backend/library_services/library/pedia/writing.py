"""Writing rules and one offline tokenizer for the editor and committed records."""
import base64
from functools import lru_cache
import gzip
import hashlib
from pathlib import Path
import re

import yaml

from common import checkout_root
from hostrun.agent_service import CommandError


KINDS = frozenset({"term", "qna", "frontier"})
CL100K_HASH = "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"
CL100K_PATTERN = r"'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}++|\p{N}{1,3}+| ?[^\s\p{L}\p{N}]++[\r\n]*+|\s++$|\s*[\r\n]|\s+(?!\S)|\s"
LIST_SECTION = re.compile(
    r"^\s*(?:#{1,6}\s+)?(?:资料来源|参考来源|来源|相关术语|关联术语|别名|sources?|references?|related terms?|aliases)\s*[:：]|\[\[term:",
    re.IGNORECASE | re.MULTILINE,
)
TERM_LABELS = {"title": "标题", "aliases": "别名", "content": "释义"}


@lru_cache(maxsize=1)
def _tokenizer():
    from tiktoken import Encoding

    vocabulary = gzip.decompress(Path(__file__).with_name("cl100k_base.tiktoken.gz").read_bytes())
    if hashlib.sha256(vocabulary).hexdigest() != CL100K_HASH:
        raise ValueError("知识写作分词词表校验失败。")
    ranks = {}
    for line in vocabulary.splitlines():
        token, rank = line.split()
        ranks[base64.b64decode(token)] = int(rank)
    return Encoding("horizon-cl100k-base", pat_str=CL100K_PATTERN,
                    mergeable_ranks=ranks, special_tokens={})


def token_count(value):
    """Count the exact saved Unicode text as ordinary tokens."""
    if not isinstance(value, str):
        raise ValueError("只能计算文本字段。")
    value.encode("utf-8")
    return len(_tokenizer().encode_ordinary(value))


@lru_cache(maxsize=len(KINDS))
def requirements(kind):
    if kind not in KINDS:
        raise ValueError("未知的知识条目类型。")
    path = checkout_root() / "src" / "agent" / "skills" / f"write-horizon-{kind}" / "SKILL.md"
    _, header, _ = path.read_text(encoding="utf-8").split("---", 2)
    return yaml.safe_load(header)["horizon-writing"]


def field_counts(kind, values):
    spec = requirements(kind)
    return {field: token_count(value) for field, value in values.items() if field in spec["token_limits"]}


def validate_token_fields(kind, fields, previous, *, labels):
    limits = requirements(kind)["token_limits"]
    changed = {field: value for field, value in fields.items() if value != previous.get(field)}
    for field, count in field_counts(kind, changed).items():
        limit = limits[field]
        if count > limit:
            error = CommandError("writing_limit", f"{labels[field]}超过上限（{count} / {limit} tokens）。")
            error.details = {"field": field, "tokens": count, "limit": limit}
            raise error


def validate_term(fields, previous=None):
    previous = previous or {}
    for field in ("title", "aliases"):
        if field not in fields or fields[field] == previous.get(field):
            continue
        names = [fields[field]] if field == "title" else fields[field]
        if any(len(name.splitlines()) != 1 or any(ch in name for ch in "\r\n\u2028\u2029") for name in names):
            raise CommandError("invalid_term_writing", f"{TERM_LABELS[field]}中的每项只能填写一个独立称谓。")
    if "content" in fields and fields["content"] != previous.get("content") and LIST_SECTION.search(fields["content"]):
        raise CommandError("invalid_term_writing", "请将资料来源、别名和关联术语放在独立的结构化字段中。")
    validate_token_fields("term", fields, previous, labels=TERM_LABELS)


SOURCE_SECTION = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]+)?(?:\*\*)?(?:资料来源|参考资料|参考来源|参考文献|来源|Sources?|References?)(?:\*\*)?[ \t]*(?:[:：](?:\*\*)?|(?=\r?$))",
    re.IGNORECASE | re.MULTILINE,
)


def validate_qna(fields, previous=None):
    previous = previous or {}
    answer = fields.get("answer")
    if answer is not None and answer != previous.get("answer") and (
        SOURCE_SECTION.search(answer) or LIST_SECTION.search(answer)
    ):
        raise CommandError("invalid_qna_writing", "解答正文只直接回答问题；请勿附资料来源或关联术语清单。")
    validate_token_fields("qna", fields, previous, labels={"answer": "解答"})


FRONTIER_UPDATE_SECTION = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]+)?(?:进展|解决记录|结论|Progress|Resolution)(?:[ \t]*[:：]|[ \t]*$)",
    re.IGNORECASE | re.MULTILINE,
)


def validate_frontier(fields, previous=None):
    previous = previous or {}
    summary = fields.get("description")
    if summary is not None and summary != previous.get("description"):
        if not summary.strip():
            raise CommandError("invalid_frontier_writing", "前沿摘要必填。")
        if SOURCE_SECTION.search(summary) or LIST_SECTION.search(summary) or FRONTIER_UPDATE_SECTION.search(summary):
            raise CommandError("invalid_frontier_writing", "前沿摘要只解释关注问题；请在独立进展和解决记录中记录变化。")
    validate_token_fields("frontier", fields, previous, labels={"description": "前沿摘要"})
