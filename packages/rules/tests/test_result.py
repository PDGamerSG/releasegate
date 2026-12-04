# pyright: reportUnnecessaryTypeIgnoreComment=true
"""A rule result cannot pass or fail without evidence, by type and at runtime.

The type half of the guarantee lives in the ``# pyright: ignore[reportArgumentType]``
comments below. This file turns on ``reportUnnecessaryTypeIgnoreComment``, so if
``passed`` or ``failed`` ever accepted an empty or possibly empty evidence argument,
the ignore would become unnecessary and ``pyright`` (run in CI) would fail.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from releasegate_core.enums import Role, RuleId, RuleStatus
from releasegate_core.evidence import Evidence, Finding
from releasegate_rules.result import HandoffHint, RuleResult, collect_evidence, rule_code

from .conftest import cite

PO = cite("Main breaker 4000AF/4000AT", page=2)
SUB = cite("MAIN: 3200AF/3200AT", doc_id="sub-262300-003-rb", page=5)


def test_pass_and_fail_carry_their_evidence() -> None:
    passed = RuleResult.passed(
        RuleId.R1, code="R1.po_executed", detail="PO Rev 3 is executed.", evidence=(PO,)
    )
    failed = RuleResult.failed(
        RuleId.R5,
        code="R5.attribute_mismatch",
        detail="Main breaker frame: PO Rev 3 = 4000 A; approved submittal Rev B = 3200 A.",
        evidence=(PO, SUB),
        subject="main_breaker_frame",
        inputs={"po_revision": "3", "submittal_revision": "B"},
    )
    assert passed.status is RuleStatus.PASS
    assert passed.evidence == (PO,)
    assert failed.status is RuleStatus.FAIL
    assert failed.evidence == (PO, SUB)
    assert failed.inputs == {"po_revision": "3", "submittal_revision": "B"}


def test_unresolved_may_stand_without_evidence() -> None:
    result = RuleResult.unresolved(
        RuleId.R6, code="R6.no_authority_matrix", detail="No authority matrix was supplied."
    )
    assert result.status is RuleStatus.UNRESOLVED
    assert result.evidence == ()


def test_passed_rejects_empty_evidence_by_type_and_at_runtime() -> None:
    with pytest.raises(ValidationError, match="needs evidence"):
        RuleResult.passed(
            RuleId.R1,
            code="R1.po_executed",
            detail="PO Rev 3 is executed.",
            evidence=(),  # pyright: ignore[reportArgumentType]
        )


def test_failed_rejects_empty_evidence_by_type_and_at_runtime() -> None:
    with pytest.raises(ValidationError, match="needs evidence"):
        RuleResult.failed(
            RuleId.R5,
            code="R5.attribute_mismatch",
            detail="Main breaker frame differs.",
            evidence=(),  # pyright: ignore[reportArgumentType]
        )


def test_passed_rejects_evidence_that_might_be_empty_by_type() -> None:
    gathered: list[Evidence] = []
    with pytest.raises(ValidationError, match="needs evidence"):
        RuleResult.passed(
            RuleId.R10,
            code="R10.all_cited",
            detail="Every prerequisite cites a source.",
            evidence=tuple(gathered),  # pyright: ignore[reportArgumentType]
        )


@pytest.mark.parametrize("status", [RuleStatus.PASS, RuleStatus.FAIL])
def test_direct_construction_without_evidence_is_rejected(status: RuleStatus) -> None:
    with pytest.raises(ValidationError, match="needs evidence"):
        RuleResult(rule=RuleId.R3, status=status, code="R3.approved", detail="Approved.")


@pytest.mark.parametrize("status", ["pass", "fail"])
def test_json_without_evidence_is_rejected(status: str) -> None:
    data: dict[str, Any] = {
        "rule": "R3",
        "status": status,
        "code": "R3.approved",
        "detail": "Approved.",
        "evidence": [],
    }
    with pytest.raises(ValidationError, match="needs evidence"):
        RuleResult.model_validate(data)


def test_results_are_frozen() -> None:
    result = RuleResult.passed(RuleId.R1, code="R1.po_executed", detail="ok", evidence=(PO,))
    with pytest.raises(ValidationError):
        result.status = RuleStatus.FAIL


@pytest.mark.parametrize(
    ("rule", "code", "message"),
    [
        (RuleId.R5, "attribute_mismatch", "must look like"),
        (RuleId.R5, "R5.Attribute-Mismatch", "must look like"),
        (RuleId.R5, "R11.attribute_mismatch", "must look like"),
        (RuleId.R5, "R4.note_open", "does not belong to rule R5"),
        (RuleId.R1, "R10.all_cited", "does not belong to rule R1"),
    ],
)
def test_code_is_a_stable_machine_code_of_its_own_rule(
    rule: RuleId, code: str, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        RuleResult.unresolved(rule, code=code, detail="x")


def test_rule_code_prefixes_the_rule() -> None:
    assert rule_code(RuleId.R10, "uncited_prerequisite") == "R10.uncited_prerequisite"


def test_a_passing_result_cannot_hand_off() -> None:
    hint = HandoffHint(role=Role.BUYER, reason="x", evidence_needed="y")
    with pytest.raises(ValidationError, match="nobody to hand off"):
        RuleResult(
            rule=RuleId.R8,
            status=RuleStatus.PASS,
            code="R8.price_confirmed",
            detail="Price confirmed.",
            evidence=(PO,),
            handoff=hint,
        )


def test_handoff_hint_becomes_an_envelope_handoff() -> None:
    hint = HandoffHint(
        role=Role.ENGINEER_OF_RECORD,
        reason="Configuration changed after approval",
        evidence_needed="Approved resubmittal covering PO Rev 3 configuration",
        question="Can you review a Rev C resubmittal?",
    )
    handoff = hint.to_handoff(RuleId.R5, due_date=date(2026, 12, 14))
    assert handoff.rule == "R5"
    assert handoff.role is Role.ENGINEER_OF_RECORD
    assert handoff.due_date == date(2026, 12, 14)
    assert handoff.question == "Can you review a Rev C resubmittal?"


def test_to_finding_keeps_rule_status_code_detail_and_evidence() -> None:
    result = RuleResult.failed(
        RuleId.R5,
        code="R5.attribute_mismatch",
        detail="Main breaker frame: PO Rev 3 = 4000 A; approved submittal Rev B = 3200 A.",
        evidence=(PO, SUB),
    )
    assert result.to_finding() == Finding(
        rule="R5",
        status=RuleStatus.FAIL,
        detail="Main breaker frame: PO Rev 3 = 4000 A; approved submittal Rev B = 3200 A.",
        code="R5.attribute_mismatch",
        evidence=[PO, SUB],
    )


def test_result_round_trips_through_json() -> None:
    result = RuleResult.failed(
        RuleId.R5,
        code="R5.attribute_mismatch",
        detail="differs",
        evidence=(PO, SUB),
        subject="main_breaker_frame",
        inputs={"po_revision": "3"},
        handoff=HandoffHint(role=Role.ENGINEER_OF_RECORD, reason="r", evidence_needed="e"),
    )
    assert RuleResult.model_validate_json(result.model_dump_json()) == result


def test_collect_evidence_keeps_order_and_drops_repeats() -> None:
    assert collect_evidence([PO, SUB], [PO]) == (PO, SUB)


def test_collect_evidence_returns_none_when_nothing_is_cited() -> None:
    assert collect_evidence() is None
    assert collect_evidence([], []) is None


def test_collected_evidence_feeds_a_pass_only_after_the_empty_case_is_handled() -> None:
    evidence = collect_evidence([PO])
    assert evidence is not None
    result = RuleResult.passed(RuleId.R1, code="R1.po_executed", detail="ok", evidence=evidence)
    assert result.evidence == (PO,)
