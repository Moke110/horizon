"""Validate an Executor's complete audit before deciding what may happen to a draft."""
import re
import unicodedata

from hostrun.desktop_services.term_review import ReviewRequired


ACTIONS = {
    ("definite", "contradictory"): "rebuild",
    ("definite", "biased"): "rebuild",
    ("probable", "contradictory"): "rebuild",
    ("probable", "biased"): "requires_confirmation",
    ("open", "contradictory"): "requires_confirmation",
    ("open", "biased"): "automatic",
}


def _required_text(record, field):
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ReviewRequired("核查结果缺少理由或依据。")
    return value.strip()


def _proof(check, read):
    evidence = check.get("evidence")
    if not isinstance(evidence, dict) or evidence.get("kind") not in ("original", "reproduction"):
        raise ReviewRequired("硬错误需要可核验原始资料或可复现依据。")
    ref = _required_text(evidence, "cache_ref")
    quote = _required_text(evidence, "quote")
    details = "source" if evidence["kind"] == "original" else "procedure"
    _required_text(evidence, details)
    if evidence["kind"] == "original" and not evidence["source"].startswith(("https://", "http://")):
        raise ReviewRequired("原始资料缺少可核验来源依据。")
    try:
        data = read(ref)
    except (OSError, ValueError) as error:
        raise ReviewRequired("无法读取核查证据。") from error
    if quote.encode("utf-8") not in data:
        from hostrun.report_review import visible_text
        try:
            matching = " ".join(quote.split()) in visible_text(data)
        except ValueError:
            matching = False
        if not matching:
            raise ReviewRequired("硬错误依据缺少可核验的原句。")
    return evidence


def _key(check, reason):
    value = check.get("reason_key", reason)
    if not isinstance(value, str):
        raise ReviewRequired("核查理由标识无效。")
    content = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[\W_]", "", content) or reason


def audit_differences(findings, entries, verification, read_evidence, previous):
    checks = verification.get("checks") if isinstance(verification, dict) else None
    if (not isinstance(checks, list) or len(checks) != len(findings)
            or any(not isinstance(check, dict) or type(check.get("index")) is not int for check in checks)
            or {check["index"] for check in checks} != set(range(len(findings)))):
        raise ReviewRequired("必须完整核查同版本的全部审核发现。")
    changes, omissions = [], []
    for check in sorted(checks, key=lambda item: item["index"]):
        finding = findings[check["index"]]
        item_id = finding.get("item_id")
        entry = entries.get(item_id)
        classification = check.get("classification")
        reason = _required_text(check, "reason")
        reason_key = _key(check, reason)
        common = {"finding": finding, "entry": entry, "reason": reason, "reason_key": reason_key}
        if check.get("hard_error") is True:
            evidence = _proof(check, read_evidence)
            changes.append({**common, "action": "rebuild", "classification": "hard_error", "evidence": evidence})
        elif classification == "omission" and item_id is None:
            omissions.append({**common, "proposed_content": check.get("proposed_content")})
        elif classification != "no_difference":
            action = ACTIONS.get((entry.get("certainty"), classification)) if entry else None
            if action is None:
                raise ReviewRequired("核查必须把差异对应到当前百科条目及确定性。")
            change = {**common, "action": action, "classification": classification}
            if action != "rebuild":
                change["proposed_content"] = _required_text(check, "proposed_content")
            changes.append(change)

    blocked = [change for change in changes if change["action"] == "rebuild"]
    def fingerprint(change):
        issue = "hard_error" if change["classification"] == "hard_error" else change["finding"].get("item_id")
        return issue, change["reason_key"]

    fingerprints = {fingerprint(change) for audit in previous if audit["decision"] == "rebuild"
                    for change in audit["changes"] if change["action"] == "rebuild"}
    repeats = [change for change in blocked if fingerprint(change) in fingerprints]
    actions = {change["action"] for change in changes}
    decision = next((action for action in ("rebuild", "requires_confirmation", "automatic") if action in actions), "approved")
    return {"decision": "user_action" if repeats else decision, "changes": changes, "omissions": omissions,
            "repeated": repeats}
