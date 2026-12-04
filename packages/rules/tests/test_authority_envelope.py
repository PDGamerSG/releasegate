"""authority_envelope: tool 4's envelope, findings and hand-offs. Synthetic."""

from __future__ import annotations

from datetime import date

from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus
from releasegate_core.envelope import Envelope
from releasegate_core.ids import IdPrefix, new_id
from releasegate_rules.authority import AuthorityResult, authority_envelope

from .authority_records import EOR, OWNER, PE, delegation, release_by, run, stamp_by


def envelope(result: AuthorityResult) -> Envelope:
    return authority_envelope(result, run_id=new_id(IdPrefix.RUN), synthetic_data=True)


def test_authorized_approval_is_ok_with_cited_findings() -> None:
    result_envelope = envelope(run([stamp_by(EOR)]))
    assert result_envelope.status is EnvelopeStatus.OK
    assert result_envelope.confidence == 1.0
    approval = next(f for f in result_envelope.findings if f.rule == "authority.approval.dt-510")
    assert approval.status is RuleStatus.PASS
    assert {e.doc_id for e in approval.evidence} == {"dt-510", "delta-authority-matrix"}
    role = next(
        f for f in result_envelope.findings if f.rule == "authority.role.engineer_of_record"
    )
    assert role.status is RuleStatus.PASS
    assert result_envelope.handoff is None


def test_expired_delegation_fails_and_goes_to_the_engineer_of_record() -> None:
    result = run([stamp_by(PE)], delegations=[delegation(date(2026, 6, 3), date(2026, 6, 16))])
    result_envelope = envelope(result)
    assert result_envelope.status is EnvelopeStatus.OK
    failing = [f for f in result_envelope.findings if f.status is RuleStatus.FAIL]
    assert {f.rule for f in failing} == {
        "authority.approval.dt-510",
        "authority.role.engineer_of_record",
    }
    handoff = result_envelope.handoff
    assert handoff is not None
    assert handoff.role is Role.ENGINEER_OF_RECORD
    assert handoff.rule == "R6"
    assert "in force on 2026-06-17" in handoff.evidence_needed
    assert result_envelope.summary.startswith("Not authorized:")


def test_missing_matrix_needs_the_project_manager() -> None:
    result_envelope = envelope(run([stamp_by(EOR)], matrix=[]))
    assert result_envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert result_envelope.confidence == 0.0
    assert result_envelope.handoff is not None
    assert result_envelope.handoff.role is Role.PROJECT_MANAGER
    assert "authority matrix" in result_envelope.handoff.evidence_needed


def test_unclear_identity_asks_who_signed() -> None:
    result_envelope = envelope(run([stamp_by("C. Lindqvist")]))
    assert result_envelope.status is EnvelopeStatus.NEEDS_HUMAN
    handoff = result_envelope.handoff
    assert handoff is not None
    assert handoff.role is Role.DOCUMENT_CONTROLLER
    assert handoff.question == (
        "Is 'C. Lindqvist', who signed dt-510, the same person as 'Carys Lindqvist'?"
    )


def test_unauthorized_release_goes_to_the_owners_representative_under_r9() -> None:
    result_envelope = envelope(
        run([stamp_by(EOR)], releases=[release_by(EOR, day=date(2026, 11, 24))])
    )
    release = next(f for f in result_envelope.findings if f.rule == "authority.release.email-1")
    assert release.status is RuleStatus.FAIL
    assert result_envelope.handoff is not None
    assert result_envelope.handoff.role is Role.OWNER_REPRESENTATIVE
    assert result_envelope.handoff.rule == "R9"


def test_missing_owner_approval_on_ofci_hands_off_to_the_owner() -> None:
    result_envelope = envelope(run([stamp_by(EOR)], owner_furnished=True))
    roles = [h.role for h in result_envelope.handoffs]
    assert roles == [Role.OWNER_REPRESENTATIVE]


def test_no_approval_on_file_abstains() -> None:
    result_envelope = envelope(run([]))
    assert result_envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert result_envelope.findings[-1].code == "authority.no_approval"


def test_low_confidence_signer_lowers_confidence() -> None:
    stamp = stamp_by(OWNER)
    assert stamp.reviewer_name is not None
    shaky = stamp.reviewer_name.model_copy(update={"confidence": 0.7})
    result_envelope = envelope(run([stamp.model_copy(update={"reviewer_name": shaky})]))
    assert result_envelope.confidence == 0.7
