"""Release rules R1 to R3 on synthetic records with cited inputs."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from releasegate_core.enums import (
    Disposition,
    EvidenceKind,
    ExtractionMethod,
    Role,
    RuleId,
    RuleStatus,
)
from releasegate_core.records import PoStatus, Readability, Stamp, SubmittalRevision, Transmittal
from releasegate_rules.checks import (
    ControllingPoExecuted,
    ControllingSubmittalIdentified,
    DispositionPermitsFabrication,
)
from releasegate_rules.registry import RuleRegistry, run_rule

from .conftest import make_context, make_policy
from .test_controlling import D1, D2, D3, g, po, stamp, sub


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


@pytest.mark.parametrize(
    ("disposition", "expected"),
    [
        (Disposition.APPROVED, RuleStatus.PASS),
        (Disposition.APPROVED_AS_NOTED, RuleStatus.PASS),
        (Disposition.REVISE_AND_RESUBMIT, RuleStatus.FAIL),
        (Disposition.REJECTED, RuleStatus.FAIL),
        (Disposition.FOR_RECORD_ONLY, RuleStatus.FAIL),
        (None, RuleStatus.UNRESOLVED),
    ],
)
def test_disposition_must_permit_fabrication(
    disposition: Disposition | None, expected: RuleStatus
) -> None:
    named = stamp("B", D2)
    read = g(disposition, disposition.value, named.doc_id) if disposition else None
    (result,) = run_rule(
        DispositionPermitsFabrication(),
        make_context(
            submittal_revisions=[sub("B", D1)],
            stamps=[named.model_copy(update={"disposition": read})],
        ),
    )
    assert result.status is expected
    assert result.evidence[0].doc_id == named.doc_id


def test_for_record_only_can_pass_with_explicit_policy_evidence() -> None:
    named = stamp("B", D2)
    read = g(Disposition.FOR_RECORD_ONLY, "FOR RECORD ONLY", named.doc_id)
    (result,) = run_rule(
        DispositionPermitsFabrication(),
        make_context(
            policy=make_policy(approvals={"for_record_only_permits_release": True}),
            submittal_revisions=[sub("B", D1)],
            stamps=[named.model_copy(update={"disposition": read})],
        ),
    )
    assert (result.status, result.code) == (RuleStatus.PASS, "R3.for_record_only_permitted")
    assert any(evidence.kind is EvidenceKind.POLICY for evidence in result.evidence)


@pytest.mark.parametrize("revision", [None, "B"])
def test_unreadable_stamp_requires_rescan(revision: str | None) -> None:
    unreadable = Stamp(
        doc_id="stamp-unreadable",
        readability=Readability.UNREADABLE,
        applies_to_revision=g(revision, revision, "stamp-unreadable") if revision else None,
    )
    (result,) = run_rule(
        DispositionPermitsFabrication(),
        make_context(submittal_revisions=[sub("B", D1)], stamps=[unreadable]),
    )
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R3.stamp_unreadable")
    assert result.handoff is not None
    assert "rescan" in result.handoff.evidence_needed


@pytest.mark.parametrize(("day", "conflict"), [(D3, True), (date(2026, 12, 20), False)])
def test_review_transmittal_only_counts_if_known_as_of(day: date, conflict: bool) -> None:
    doc_id = "transmittal-b"
    transmittal = Transmittal(
        doc_id=doc_id,
        transmittal_date=g(day, day.isoformat(), doc_id),
        submittal_number=g("26 23 00-001", "26 23 00-001", doc_id),
        revision=g("B", "B", doc_id),
        disposition=g(Disposition.REJECTED, "REJECTED", doc_id),
    )
    results = run_rule(
        DispositionPermitsFabrication(),
        make_context(
            submittal_revisions=[sub("B", D1)],
            stamps=[stamp("B", D2)],
            transmittals=[transmittal],
        ),
    )
    assert any(result.code == "R3.transmittal_disagrees" for result in results) is conflict


@pytest.mark.parametrize(
    ("tag", "rule_id", "expected", "code"),
    [
        ("XFMR-D111", RuleId.R2, RuleStatus.FAIL, "R2.superseded_without_review"),
        ("GEN-D109", RuleId.R3, RuleStatus.UNRESOLVED, "R3.stamp_unreadable"),
    ],
)
def test_dev_adversarial_submittal_records(
    tag: str, rule_id: RuleId, expected: RuleStatus, code: str
) -> None:
    root = Path(__file__).resolve().parents[3]
    labels = json.loads((root / "data" / "labels" / "DELTA.json").read_text())
    scenario = next(s for s in labels["scenarios"] if s["package_tag"] == tag)
    revisions: dict[str, SubmittalRevision] = {}
    reviews: dict[str, Stamp] = {}
    for document in scenario["documents"]:
        if document["doc_type"] != "submittal":
            continue
        facts: dict[str, Any] = document["facts"]
        revision = facts["revision"]
        number = facts["submittal_number"]
        revisions[revision] = sub(revision, date.fromisoformat(facts["issued"]), number)
        if "stamp_revision" not in facts:
            continue
        ref = facts["stamp_revision"]
        doc_id = document["doc_id"]
        if document["copy_kind"] == "native":
            reviews[ref] = stamp(ref, date.fromisoformat(facts["reviewed_on"]), number)
        elif ref not in reviews:
            reviews[ref] = Stamp(doc_id=doc_id, readability=Readability.UNREADABLE)
    trace = RuleRegistry(
        [ControllingPoExecuted(), ControllingSubmittalIdentified(), DispositionPermitsFabrication()]
    ).evaluate(
        make_context(submittal_revisions=list(revisions.values()), stamps=list(reviews.values()))
    )
    result = trace.entry(rule_id).results[0]
    assert (result.status, result.code) == (expected, code)
    assert result.handoff is not None
    assert trace.status_of(RuleId.R4) is RuleStatus.UNRESOLVED


def test_a_written_approval_is_not_compared_with_the_returned_transmittal() -> None:
    doc_id = "transmittal-b"
    transmittal = Transmittal(
        doc_id=doc_id,
        transmittal_date=g(D3, D3.isoformat(), doc_id),
        submittal_number=g("26 23 00-001", "26 23 00-001", doc_id),
        revision=g("B", "B", doc_id),
        disposition=g(Disposition.APPROVED_AS_NOTED, "APPROVED AS NOTED", doc_id),
    )
    returned = stamp("B", D2).model_copy(
        update={"disposition": g(Disposition.APPROVED_AS_NOTED, "APPROVED AS NOTED", "stamp-b")}
    )
    owner = stamp("B", D3).model_copy(
        update={
            "doc_id": "owner-email",
            "disposition": g(Disposition.APPROVED, "approves", "owner-email"),
            "method": ExtractionMethod.EMAIL,
        }
    )
    results = run_rule(
        DispositionPermitsFabrication(),
        make_context(
            submittal_revisions=[sub("B", D1)],
            stamps=[returned, owner],
            transmittals=[transmittal],
        ),
    )
    assert {r.status for r in results} == {RuleStatus.PASS}
    assert {r.subject for r in results} >= {"owner-email"}
