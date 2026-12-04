"""resolve_controlling_records: PO and submittal chains, decided or abstained. Synthetic."""

from __future__ import annotations

from datetime import date
from typing import Any

from releasegate_core.enums import Disposition, DocType, EnvelopeStatus, Role, RuleStatus
from releasegate_core.envelope import Envelope
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.records import Grounded, PoRevision, PoStatus, Stamp, SubmittalRevision
from releasegate_rules.controlling import (
    ControllingRecords,
    ResolutionStatus,
    controlling_envelope,
    resolve_controlling_records,
)
from releasegate_rules.revisions import OrderBasis

from .conftest import cite, make_policy, make_records


def g[T](value: T, quote: str, doc: str) -> Grounded[T]:
    return Grounded[T](value=value, evidence=cite(quote, doc_id=doc))


def po(
    rev: str,
    day: date | None,
    *,
    executed: bool | None = True,
    number: str = "PO-ALPHA-1001",
    supersedes: str | None = None,
    status: PoStatus | None = None,
) -> PoRevision:
    doc = f"po-{number.lower()}-r{rev.lower().replace(' ', '')}"
    return PoRevision(
        doc_id=doc,
        po_number=g(number, number, doc),
        revision=g(rev, f"Revision {rev}", doc),
        revision_date=g(day, day.isoformat(), doc) if day else None,
        executed=g(executed, "Signed", doc) if executed is not None else None,
        supersedes=g(supersedes, f"Supersedes Rev {supersedes}", doc) if supersedes else None,
        status=g(status, status.value, doc) if status else None,
    )


def sub(rev: str, day: date | None, number: str = "26 23 00-001") -> SubmittalRevision:
    doc = f"sub-{rev.lower()}"
    return SubmittalRevision(
        doc_id=doc,
        submittal_number=g(number, number, doc),
        revision=g(rev, f"Rev {rev}", doc),
        revision_date=g(day, day.isoformat(), doc) if day else None,
    )


def stamp(rev: str | None, day: date, number: str | None = "26 23 00-001") -> Stamp:
    doc = f"stamp-{(rev or 'x').lower()}-{day.isoformat()}"
    return Stamp(
        doc_id=doc,
        submittal_number=g(number, number, doc) if number else None,
        applies_to_revision=g(rev, f"Rev {rev}", doc) if rev else None,
        disposition=g(Disposition.APPROVED, "NO EXCEPTIONS TAKEN", doc),
        stamp_date=g(day, day.isoformat(), doc),
    )


def resolve(**records: Any) -> ControllingRecords:
    return resolve_controlling_records(make_records(**records), make_policy())


D1, D2, D3 = date(2026, 6, 1), date(2026, 8, 3), date(2026, 10, 12)


# --- purchase orders --------------------------------------------------------------


def test_no_purchase_order_is_missing() -> None:
    result = resolve()
    assert result.po.status is ResolutionStatus.MISSING
    assert result.status is ResolutionStatus.MISSING


def test_single_executed_revision_controls() -> None:
    result = resolve(po_revisions=[po("0", D1)])
    assert result.po.status is ResolutionStatus.RESOLVED
    assert result.po.basis is OrderBasis.SINGLE
    assert result.po.controlling is result.po.latest


def test_latest_executed_revision_controls_and_older_are_superseded() -> None:
    result = resolve(po_revisions=[po("3", D3), po("1", D1), po("2", D2)])
    assert result.po.basis is OrderBasis.REVISION_LABELS
    assert result.po.latest is not None
    assert result.po.latest.revision.value == "3"
    assert result.po.controlling is result.po.latest
    assert [r.revision for r in result.po.superseded] == ["1", "2"]


def test_unsigned_latest_revision_leaves_earlier_one_controlling() -> None:
    result = resolve(po_revisions=[po("1", D1), po("2", D2), po("3", D3, executed=False)])
    assert result.po.status is ResolutionStatus.RESOLVED
    assert result.po.latest is not None
    assert result.po.controlling is not None
    assert result.po.latest.revision.value == "3"
    assert result.po.controlling.revision.value == "2"
    assert result.po.latest_is_executed is False


def test_unreadable_signature_on_latest_revision_is_ambiguous() -> None:
    result = resolve(po_revisions=[po("1", D1), po("2", D2, executed=None)])
    assert result.po.status is ResolutionStatus.AMBIGUOUS
    assert [a.code for a in result.po.ambiguities] == ["execution_unknown"]
    assert "signed" in result.po.ambiguities[0].question


def test_explicit_supersession_orders_mixed_labels() -> None:
    revisions = [po("0", D2, supersedes="B"), po("A", D1), po("B", D1, supersedes="A")]
    result = resolve(po_revisions=revisions)
    assert result.po.basis is OrderBasis.EXPLICIT_SUPERSESSION
    assert result.po.latest is not None
    assert result.po.latest.revision.value == "0"
    assert [r.revision for r in result.po.superseded] == ["A", "B"]


def test_mixed_labels_without_links_fall_back_to_distinct_dates() -> None:
    result = resolve(po_revisions=[po("0", D3), po("A", D1), po("B", D2)])
    assert result.po.basis is OrderBasis.DATES
    assert result.po.latest is not None
    assert result.po.latest.revision.value == "0"


def test_mixed_labels_with_missing_dates_abstain() -> None:
    result = resolve(po_revisions=[po("0", None), po("A", D1)])
    assert result.po.status is ResolutionStatus.AMBIGUOUS
    assert result.po.controlling is None
    assert result.po.ambiguities[0].code == "revision_order_unclear"


def test_labels_and_dates_that_disagree_abstain() -> None:
    result = resolve(po_revisions=[po("1", D2), po("2", D1)])
    assert result.po.status is ResolutionStatus.AMBIGUOUS
    problem = result.po.ambiguities[0]
    assert problem.code == "date_order_conflict"
    assert len(problem.evidence) == 2


def test_two_documents_claiming_one_revision_abstain() -> None:
    first = po("3", D2)
    second = po("Rev 03", D3).model_copy(update={"doc_id": "po-alpha-1001-r3-copy"})
    result = resolve(po_revisions=[po("2", D1), first, second])
    assert result.po.status is ResolutionStatus.AMBIGUOUS
    assert result.po.ambiguities[0].code == "duplicate_revision"


def test_revision_dated_after_as_of_is_not_known_yet() -> None:
    result = resolve(po_revisions=[po("1", D1), po("2", date(2027, 1, 5))])
    assert result.po.latest is not None
    assert result.po.latest.revision.value == "1"


def test_two_live_purchase_orders_abstain() -> None:
    result = resolve(po_revisions=[po("1", D1), po("1", D2, number="PO-ALPHA-1009")])
    assert result.po.status is ResolutionStatus.AMBIGUOUS
    assert result.po.ambiguities[0].code == "several_purchase_orders"


def test_a_cancelled_purchase_order_does_not_compete() -> None:
    cancelled = po("1", D1, number="PO-ALPHA-0999", status=PoStatus.CANCELLED)
    result = resolve(po_revisions=[cancelled, po("1", D2)])
    assert result.po.status is ResolutionStatus.RESOLVED
    assert result.po.po_number == "PO-ALPHA-1001"


def test_held_purchase_order_is_reported_as_stopped() -> None:
    result = resolve(po_revisions=[po("1", D1), po("2", D2, status=PoStatus.ON_HOLD)])
    assert result.po.stopped is PoStatus.ON_HOLD


# --- submittals ----------------------------------------------------------------------


def test_stamp_on_superseded_revision_is_flagged() -> None:
    """Adversarial case 4: the stamp names Rev B while Rev C controls."""
    result = resolve(
        submittal_revisions=[sub("B", D1), sub("C", D2)],
        stamps=[stamp("B", D1)],
    )
    resolution = result.submittal
    assert resolution.status is ResolutionStatus.RESOLVED
    assert resolution.latest is not None
    assert resolution.reviewed is not None
    assert resolution.latest.revision.value == "C"
    assert resolution.reviewed.revision.value == "B"
    assert resolution.superseded_without_review is True


def test_stamp_on_latest_revision_is_its_review() -> None:
    result = resolve(
        submittal_revisions=[sub("A", D1), sub("B", D2)],
        stamps=[stamp("A", D1), stamp("Rev. B", D3)],
    )
    resolution = result.submittal
    assert resolution.reviewed is resolution.latest
    assert resolution.superseded_without_review is False
    assert [s.doc_id for s in resolution.stamps] == [f"stamp-rev. b-{D3.isoformat()}"]


def test_unreviewed_submittal_has_no_reviewed_revision() -> None:
    result = resolve(submittal_revisions=[sub("A", D1)])
    assert result.submittal.reviewed is None
    assert result.submittal.superseded_without_review is False


def test_stamp_naming_an_unknown_revision_abstains() -> None:
    result = resolve(submittal_revisions=[sub("A", D1)], stamps=[stamp("D", D2)])
    assert result.submittal.status is ResolutionStatus.AMBIGUOUS
    assert result.submittal.ambiguities[0].code == "stamp_revision_unknown"
    assert result.submittal.reviewed is None


def test_stamp_without_a_revision_abstains() -> None:
    result = resolve(submittal_revisions=[sub("A", D1)], stamps=[stamp(None, D2)])
    assert result.submittal.ambiguities[0].code == "stamp_revision_unknown"


def test_stamp_for_another_submittal_does_not_count() -> None:
    result = resolve(
        submittal_revisions=[sub("A", D1)],
        stamps=[stamp("A", D2, number="26 24 13-001")],
    )
    assert result.submittal.reviewed is None
    assert result.submittal.status is ResolutionStatus.AMBIGUOUS


def test_stamp_dated_after_as_of_is_ignored() -> None:
    result = resolve(submittal_revisions=[sub("A", D1)], stamps=[stamp("A", date(2027, 2, 1))])
    assert result.submittal.reviewed is None
    assert result.submittal.status is ResolutionStatus.RESOLVED


def test_two_submittal_numbers_abstain() -> None:
    result = resolve(submittal_revisions=[sub("A", D1), sub("A", D2, number="26 23 00-002")])
    assert result.submittal.ambiguities[0].code == "several_submittals"


# --- precedence -----------------------------------------------------------------------


def test_contract_precedence_is_cited_from_policy() -> None:
    result = resolve()
    assert result.precedence[0] is DocType.CONTRACT
    assert result.precedence_evidence.quote.startswith("precedence: [contract")


# --- envelope -------------------------------------------------------------------------


def _envelope(**records: Any) -> Envelope:
    return controlling_envelope(
        resolve(**records), run_id=new_id(IdPrefix.RUN), synthetic_data=True
    )


def test_resolved_chains_give_an_ok_envelope_with_cited_findings() -> None:
    envelope = _envelope(
        po_revisions=[po("1", D1), po("2", D2)],
        submittal_revisions=[sub("A", D1)],
        stamps=[stamp("A", D2)],
    )
    assert envelope.status is EnvelopeStatus.OK
    assert envelope.handoff is None
    assert [f.status for f in envelope.findings] == [RuleStatus.PASS, RuleStatus.PASS]
    assert all(f.evidence for f in envelope.findings)
    assert envelope.confidence == 1.0
    assert envelope.result["po"]["latest"]["revision"]["value"] == "2"


def test_ambiguity_gives_needs_human_with_the_question() -> None:
    envelope = _envelope(
        po_revisions=[po("1", D1), po("2", D2, executed=None)],
        submittal_revisions=[sub("A", D1)],
    )
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.confidence == 0.0
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.BUYER
    assert envelope.handoff.question is not None
    assert "signed" in envelope.handoff.question
    assert envelope.findings[0].status is RuleStatus.UNRESOLVED


def test_missing_records_hand_off_to_the_people_who_hold_them() -> None:
    envelope = _envelope()
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert [h.role for h in envelope.handoffs] == [Role.BUYER, Role.DOCUMENT_CONTROLLER]
    assert {f.code for f in envelope.findings} == {
        "controlling_po.missing",
        "controlling_submittal.missing",
    }


def test_stamp_problem_goes_to_the_engineer_of_record() -> None:
    envelope = _envelope(
        po_revisions=[po("1", D1)],
        submittal_revisions=[sub("A", D1)],
        stamps=[stamp("Q", D2)],
    )
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.ENGINEER_OF_RECORD
    assert envelope.handoff.rule == "R2"
