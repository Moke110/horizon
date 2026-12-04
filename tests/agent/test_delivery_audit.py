import pytest

from hostrun.desktop_services.delivery_audit import audit_differences
from hostrun.desktop_services.term_review import ReviewRequired


@pytest.mark.parametrize(("certainty", "classification", "expected"), [
    ("definite", "contradictory", "rebuild"),
    ("definite", "biased", "rebuild"),
    ("probable", "contradictory", "rebuild"),
    ("probable", "biased", "requires_confirmation"),
    ("open", "contradictory", "requires_confirmation"),
    ("open", "biased", "automatic"),
])
def test_certainty_and_difference_matrix(certainty, classification, expected):
    finding = {"item_id": "term", "quote": "Example."}
    entry = {"card_id": "term", "certainty": certainty, "content": "Known meaning", "version": 4}
    check = {"index": 0, "classification": classification, "reason": "Meaning difference",
             "reason_key": "meaning-difference", "proposed_content": "Expanded meaning"}
    result = audit_differences([finding], {"term": entry}, {"checks": [check]}, lambda ref: b"", ())
    assert result["decision"] == expected
    assert result["changes"][0]["entry"] == entry


def test_whole_version_is_checked_before_any_automatic_change_can_be_applied():
    findings = [{"item_id": key, "quote": "Example."} for key in ("a", "b")]
    entries = {"a": {"certainty": "open"}, "b": {"certainty": "definite"}}
    check = {"classification": "biased", "reason": "Additional example", "reason_key": "example",
             "proposed_content": "Expanded"}
    result = audit_differences(findings, entries, {"checks": [{**check, "index": 0}, {**check, "index": 1}]},
                               lambda ref: b"", ())
    assert result["decision"] == "rebuild"
    assert {change["action"] for change in result["changes"]} == {"automatic", "rebuild"}
    with pytest.raises(ReviewRequired, match="完整"):
        audit_differences(findings, entries, {"checks": [{**check, "index": 0}]}, lambda ref: b"", ())


def test_hard_error_needs_verifiable_evidence_and_stops_a_repeated_rebuild():
    finding = {"item_id": "term", "quote": "Example."}
    check = {"index": 0, "classification": "no_difference", "hard_error": True, "reason": "Temperature incorrect",
             "reason_key": "incorrect-temperature", "evidence": {"kind": "original", "cache_ref": "cache:evidence",
             "quote": "Observed: 20 C", "source": "https://example.test/data"}}
    with pytest.raises(ReviewRequired, match="依据"):
        audit_differences([finding], {}, {"checks": [check]}, lambda ref: b"No matching evidence", ())
    first = audit_differences([finding], {}, {"checks": [check]}, lambda ref: b"Observed: 20 C", ())
    assert first["decision"] == "rebuild"
    second = audit_differences([finding], {}, {"checks": [check]}, lambda ref: b"Observed: 20 C", [first])
    assert second["decision"] == "user_action"
