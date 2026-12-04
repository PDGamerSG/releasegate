"""notes_envelope: tool 5's envelope, findings and hand-offs. Synthetic."""

from __future__ import annotations

from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.policy import Policy
from releasegate_rules.notes import NotesResult, notes_envelope

from .conftest import make_policy
from .notes_records import SUPPLIER, closure, note, run


def envelope(result: NotesResult, policy: Policy | None = None) -> Envelope:
    return notes_envelope(
        result, policy or make_policy(), run_id=new_id(IdPrefix.RUN), synthetic_data=True
    )


def test_closed_note_is_ok_with_a_cited_pass() -> None:
    result_envelope = envelope(run([note("1", "rating")], [closure(["1"])]))
    assert result_envelope.tool is ToolName.TRACK_REVIEW_NOTES
    assert result_envelope.status is EnvelopeStatus.OK
    assert result_envelope.confidence == 1.0
    finding = result_envelope.findings[0]
    assert finding.rule == "notes.A.1"
    assert finding.status is RuleStatus.PASS
    assert finding.code == "notes.blocking.closed"
    assert {e.doc_id for e in finding.evidence} >= {"comments-a", "email-closure"}
    assert result_envelope.summary == "All 1 release-blocking notes on revision A are closed."
    assert result_envelope.handoff is None


def test_open_note_fails_and_goes_to_the_engineer_of_record() -> None:
    result_envelope = envelope(run([note("1", "rating")], [closure(["1"], by=SUPPLIER)]))
    assert result_envelope.status is EnvelopeStatus.OK
    finding = result_envelope.findings[0]
    assert finding.status is RuleStatus.FAIL
    assert finding.code == "notes.blocking.open"
    assert "email-closure" in {e.doc_id for e in finding.evidence}
    handoff = result_envelope.handoff
    assert handoff is not None
    assert handoff.role is Role.ENGINEER_OF_RECORD
    assert handoff.rule == "R4"
    assert "note 1 on revision A is fully resolved" in handoff.evidence_needed
    assert result_envelope.summary.startswith("Open release-blocking notes:")


def test_non_blocking_open_note_passes() -> None:
    result_envelope = envelope(run([note("2", "editorial", "Typo in title block.")]))
    finding = result_envelope.findings[0]
    assert finding.status is RuleStatus.PASS
    assert finding.code == "notes.non_blocking.open"
    assert finding.detail.endswith("it does not block release")
    assert result_envelope.summary == "No release-blocking notes on revision A."


def test_unclear_closure_needs_a_person_and_abstains() -> None:
    result_envelope = envelope(run([note("1", "rating")], [closure(["1"], closes=None)]))
    assert result_envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert result_envelope.confidence == 0.0
    assert result_envelope.confidence_basis == ["abstained"]
    assert result_envelope.findings[0].status is RuleStatus.UNRESOLVED
    handoff = result_envelope.handoff
    assert handoff is not None
    assert handoff.role is Role.ENGINEER_OF_RECORD
    assert handoff.question is not None
    assert "closed, and by whom" in handoff.question


def test_handoff_goes_to_the_first_closure_role() -> None:
    policy = make_policy(notes={"closure_roles": ["project_engineer", "engineer_of_record"]})
    result_envelope = envelope(run([note("1", "rating")], policy=policy), policy)
    assert result_envelope.handoff is not None
    assert result_envelope.handoff.role is Role.PROJECT_ENGINEER


def test_no_notes_passes_citing_the_review() -> None:
    result_envelope = envelope(run([]))
    assert [f.code for f in result_envelope.findings] == ["notes.none"]
    assert result_envelope.findings[0].evidence[0].doc_id == "stamp-a"
    assert result_envelope.status is EnvelopeStatus.OK


def test_no_review_goes_to_the_document_controller() -> None:
    result_envelope = envelope(run([note("1", "rating")], stamps=[]))
    assert result_envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert result_envelope.findings[-1].code == "notes.no_review"
    roles = [h.role for h in result_envelope.handoffs]
    assert Role.DOCUMENT_CONTROLLER in roles


def test_envelope_carries_the_result() -> None:
    result = run([note("1", "rating")], [closure(["1"])])
    result_envelope = envelope(result)
    assert result_envelope.result is not None
    assert NotesResult.model_validate(result_envelope.result) == result
