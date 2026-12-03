import json

import pytest
from pydantic import BaseModel

from releasegate_core.enums import (
    DECISION_SEVERITY,
    ClockBasis,
    DecisionStatus,
    Disposition,
    DocType,
    EnvelopeStatus,
    PackageType,
    Role,
    RuleId,
    RuleStatus,
    ToolName,
)


def test_decision_values_match_spec() -> None:
    assert {s.value for s in DecisionStatus} == {"ready", "ready_partial", "blocked", "needs_human"}


def test_rule_status_values_match_spec() -> None:
    assert {s.value for s in RuleStatus} == {"pass", "fail", "unresolved"}


def test_severity_orders_blocked_first_and_ready_last() -> None:
    ordered = sorted(DecisionStatus, key=DECISION_SEVERITY.__getitem__)
    assert ordered == [
        DecisionStatus.BLOCKED,
        DecisionStatus.NEEDS_HUMAN,
        DecisionStatus.READY_PARTIAL,
        DecisionStatus.READY,
    ]


def test_every_decision_is_an_envelope_status() -> None:
    for decision in DecisionStatus:
        assert EnvelopeStatus.from_decision(decision).value == decision.value


def test_tool_names_match_spec_suite() -> None:
    assert [t.value for t in ToolName] == [
        "ingest_documents",
        "resolve_controlling_records",
        "match_configuration",
        "check_authority",
        "track_review_notes",
        "check_release_readiness",
        "compute_release_window",
        "rank_release_priority",
        "draft_actions",
        "watch_changes",
    ]


def test_rule_ids_are_r1_to_r10() -> None:
    assert [r.value for r in RuleId] == [f"R{i}" for i in range(1, 11)]


def test_clock_basis_includes_unstated() -> None:
    assert ClockBasis("unstated") is ClockBasis.UNSTATED
    assert {c.value for c in ClockBasis} == {
        "aro",
        "from_drawing_approval",
        "from_release",
        "unstated",
    }


def test_handoff_role_from_spec_example_exists() -> None:
    assert Role("engineer_of_record") is Role.ENGINEER_OF_RECORD


def test_package_types_cover_long_lead_gear() -> None:
    expected = {"switchgear", "switchboard", "transformer", "generator", "ups", "pdu", "ats"}
    assert expected <= {p.value for p in PackageType}


def test_unknown_doc_type_exists_so_classifier_never_forces_a_type() -> None:
    assert DocType("unknown") is DocType.UNKNOWN


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("NO EXCEPTIONS TAKEN", Disposition.APPROVED),
        ("No Exception Taken", Disposition.APPROVED),
        ("APPROVED", Disposition.APPROVED),
        ("Approved as Noted", Disposition.APPROVED_AS_NOTED),
        ("APPROVED AS NOTED.", Disposition.APPROVED_AS_NOTED),
        ("Make Corrections Noted", Disposition.APPROVED_AS_NOTED),
        ("FURNISH AS CORRECTED", Disposition.APPROVED_AS_NOTED),
        ("Revise and Resubmit", Disposition.REVISE_AND_RESUBMIT),
        ("REVISE & RESUBMIT", Disposition.REVISE_AND_RESUBMIT),
        ("Rejected", Disposition.REJECTED),
        ("NOT APPROVED", Disposition.REJECTED),
        ("For Record Only", Disposition.FOR_RECORD_ONLY),
        ("Reviewed for General Conformance", Disposition.FOR_RECORD_ONLY),
    ],
)
def test_disposition_parse_known_wording(text: str, expected: Disposition) -> None:
    assert Disposition.parse(text) is expected


@pytest.mark.parametrize("text", ["", "   ", "APPROVED?? maybe", "Reviewed", "See notes", "OK"])
def test_disposition_parse_never_guesses(text: str) -> None:
    assert Disposition.parse(text) is None


class _Holder(BaseModel):
    status: DecisionStatus
    rule: RuleStatus
    disposition: Disposition


def test_enums_serialize_to_plain_strings() -> None:
    holder = _Holder(
        status=DecisionStatus.NEEDS_HUMAN,
        rule=RuleStatus.UNRESOLVED,
        disposition=Disposition.APPROVED_AS_NOTED,
    )
    payload = json.loads(holder.model_dump_json())
    assert payload == {
        "status": "needs_human",
        "rule": "unresolved",
        "disposition": "approved_as_noted",
    }
    assert _Holder.model_validate(payload) == holder


def test_enums_reject_unknown_values() -> None:
    with pytest.raises(ValueError, match="maybe"):
        DecisionStatus("maybe")
