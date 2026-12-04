"""Release rules R1 to R3 on synthetic records with cited inputs."""

import pytest

from releasegate_core.enums import Role, RuleStatus
from releasegate_core.records import PoStatus
from releasegate_rules.checks import (
    ControllingPoExecuted,
    ControllingSubmittalIdentified,
)
from releasegate_rules.registry import run_rule

from .conftest import make_context
from .test_controlling import D1, D2, D3, po, stamp, sub


@pytest.mark.parametrize(
    ("executed", "status", "expected", "code"),
    [
        (True, None, RuleStatus.PASS, "R1.latest_executed"),
        (False, None, RuleStatus.FAIL, "R1.latest_unsigned"),
        (True, PoStatus.ON_HOLD, RuleStatus.FAIL, "R1.po_on_hold"),
        (True, PoStatus.CANCELLED, RuleStatus.FAIL, "R1.po_cancelled"),
        (None, None, RuleStatus.UNRESOLVED, "R1.execution_unknown"),
    ],
)
def test_latest_po_must_be_executed(
    executed: bool | None, status: PoStatus | None, expected: RuleStatus, code: str
) -> None:
    older = po("1", D1)
    latest = po("2", D2, executed=executed, status=status)
    (result,) = run_rule(ControllingPoExecuted(), make_context(po_revisions=[older, latest]))
    assert (result.status, result.code) == (expected, code)
    if expected is not RuleStatus.UNRESOLVED:
        assert any(evidence.doc_id == latest.doc_id for evidence in result.evidence)
    assert (result.handoff is None) == (expected is RuleStatus.PASS)


def test_low_confidence_signature_is_unresolved() -> None:
    latest = po("2", D2, executed=False)
    assert latest.executed is not None
    uncertain = latest.model_copy(
        update={"executed": latest.executed.model_copy(update={"confidence": 0.2})}
    )
    (result,) = run_rule(ControllingPoExecuted(), make_context(po_revisions=[uncertain]))
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R1.low_confidence")
    assert result.handoff is not None
    assert result.handoff.role is Role.DOCUMENT_CONTROLLER


@pytest.mark.parametrize(
    ("reviewed", "expected", "code"),
    [
        ("C", RuleStatus.PASS, "R2.latest_reviewed"),
        ("B", RuleStatus.FAIL, "R2.superseded_without_review"),
        (None, RuleStatus.UNRESOLVED, "R2.not_reviewed"),
    ],
)
def test_latest_submittal_must_have_its_own_review(
    reviewed: str | None, expected: RuleStatus, code: str
) -> None:
    revisions = [sub("B", D1), sub("C", D2)]
    stamps = [stamp(reviewed, D3)] if reviewed is not None else []
    (result,) = run_rule(
        ControllingSubmittalIdentified(), make_context(submittal_revisions=revisions, stamps=stamps)
    )
    assert (result.status, result.code) == (expected, code)
    assert result.evidence
    if reviewed == "B":
        assert result.handoff is not None
        assert "revision C" in result.handoff.evidence_needed


def test_low_confidence_old_stamp_does_not_prove_a_superseded_review() -> None:
    old = stamp("B", D3)
    assert old.applies_to_revision is not None
    uncertain = old.model_copy(
        update={
            "applies_to_revision": old.applies_to_revision.model_copy(update={"confidence": 0.2})
        }
    )
    results = run_rule(
        ControllingSubmittalIdentified(),
        make_context(submittal_revisions=[sub("B", D1), sub("C", D2)], stamps=[uncertain]),
    )
    assert [(result.status, result.code) for result in results] == [
        (RuleStatus.UNRESOLVED, "R2.stamp_revision_low_confidence")
    ]
