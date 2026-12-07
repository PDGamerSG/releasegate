"""draft_actions: which drafts are written, to whom, and that every point is traced."""

from __future__ import annotations

import pytest

from releasegate_actions.engine import DraftInputError, draft_actions
from releasegate_actions.templates import MISSING, NOT_SENT, PARTIAL, SYNTHETIC
from releasegate_core.drafts import Draft, DraftActionsResult
from releasegate_core.enums import (
    DraftKind,
    EnvelopeStatus,
    EvidenceKind,
    Role,
    RuleId,
    RuleStatus,
    ToolName,
)
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff

from .conftest import (
    MISMATCH,
    MISSING_SUBMITTAL,
    R9_SCOPE,
    configuration_mismatch,
    envelope,
    missing_submittal,
    open_note,
    ready_assessment,
    ready_verdict,
    request,
)


def drafts_of(result: Envelope) -> list[Draft]:
    return DraftActionsResult.model_validate(result.result).drafts


def by_kind(result: Envelope) -> dict[DraftKind, Draft]:
    return {d.kind: d for d in drafts_of(result)}


def evidence_in(envelopes: tuple[Envelope, ...]) -> list[Evidence]:
    return [e for env in envelopes for f in env.findings for e in f.evidence]


def test_a_configuration_mismatch_drafts_a_resubmittal_and_an_approval_request() -> None:
    result = draft_actions(request(configuration_mismatch()))
    drafts = by_kind(result)
    assert set(drafts) == {DraftKind.RESUBMITTAL_REQUEST, DraftKind.APPROVAL_REQUEST}

    resubmittal = drafts[DraftKind.RESUBMITTAL_REQUEST]
    assert resubmittal.to_role is Role.SUPPLIER
    assert resubmittal.from_role is Role.BUYER
    assert [p.text for p in resubmittal.points] == [
        "Main bus ampacity mismatch: PO Rev 3 = 4000 A; approved submittal Rev B = 3200 A."
    ]
    assert [c.quote for c in resubmittal.citations] == ["4000 A", "3200 A"]
    assert resubmittal.points[0].cites == [1, 2]
    assert resubmittal.points[0].sources[0].rule == "configuration.main_bus_ampacity"
    assert resubmittal.points[0].sources[0].status is RuleStatus.FAIL

    approval = drafts[DraftKind.APPROVAL_REQUEST]
    assert approval.to_role is Role.ENGINEER_OF_RECORD
    assert "Needed: An approved resubmittal covering the PO Rev 3" in (approval.points[0].text)
    assert approval.points[0].cites == [1, 2]


def test_the_matching_attribute_is_not_drafted_or_cited() -> None:
    result = draft_actions(request(configuration_mismatch()))
    assert [f.rule for f in result.findings] == [MISMATCH.rule]
    assert all("480Y/277V" not in d.body for d in drafts_of(result))


def test_every_body_is_marked_unsent_and_synthetic_and_shows_its_sources() -> None:
    for draft in drafts_of(draft_actions(request(configuration_mismatch()))):
        assert draft.status == "draft"
        assert draft.body.startswith(NOT_SENT)
        assert SYNTHETIC in draft.body
        assert '[1] po-alpha-1001-r3, page 2: "4000 A"' in draft.body
        assert '[2] sub-swgr-a-b, page 4: "3200 A"' in draft.body
        assert "1. " in draft.body
        digest = draft.citations[1].sha256 or ""
        assert draft.body.rstrip().endswith(f'"3200 A" (sha256 {digest[:12]})')


def test_a_question_makes_an_rfi_and_missing_evidence_is_said_plainly() -> None:
    result = draft_actions(request(open_note()))
    (rfi,) = drafts_of(result)
    assert rfi.kind is DraftKind.RFI
    assert rfi.to_role is Role.ENGINEER_OF_RECORD
    point = rfi.points[0]
    assert point.text.endswith("Question: Is note 3 ('Provide arc flash labels') resolved?")
    assert point.cites == []
    assert [s.rule for s in point.sources] == ["R4", "notes.B.3"]
    assert f"({MISSING})" in rfi.body
    assert "Sources" not in rfi.body


def test_the_same_hand_off_from_several_tools_is_one_point_with_every_source() -> None:
    first = missing_submittal(ToolName.CHECK_AUTHORITY)
    second = missing_submittal(ToolName.MATCH_CONFIGURATION)
    (rfi,) = drafts_of(draft_actions(request(first, second)))
    assert rfi.kind is DraftKind.RFI
    assert rfi.to_role is Role.DOCUMENT_CONTROLLER
    assert len(rfi.points) == 1
    assert {s.run_id for s in rfi.points[0].sources} == {first.run_id, second.run_id}


def test_recipients_get_one_draft_each() -> None:
    result = draft_actions(request(configuration_mismatch(), open_note(), missing_submittal()))
    keys = [(d.kind, d.to_role) for d in drafts_of(result)]
    assert keys == [
        (DraftKind.RESUBMITTAL_REQUEST, Role.SUPPLIER),
        (DraftKind.APPROVAL_REQUEST, Role.ENGINEER_OF_RECORD),
        (DraftKind.RFI, Role.ENGINEER_OF_RECORD),
        (DraftKind.RFI, Role.DOCUMENT_CONTROLLER),
    ]
    assert result.summary.startswith("4 drafts, none sent: request for resubmittal")


def test_a_request_to_the_buyer_comes_from_the_project_manager() -> None:
    handoff = Handoff(
        role=Role.BUYER,
        reason="PO Rev 3 does not state the main bus ampacity",
        evidence_needed="the main bus ampacity required by PO Rev 3",
        question="What main bus ampacity does PO Rev 3 require?",
        rule="R5",
    )
    unresolved = Finding(
        rule="configuration.main_bus_ampacity",
        status=RuleStatus.UNRESOLVED,
        detail="PO Rev 3 does not state the main bus ampacity",
    )
    env = envelope(
        ToolName.MATCH_CONFIGURATION, EnvelopeStatus.NEEDS_HUMAN, [unresolved], [handoff]
    )
    (rfi,) = drafts_of(draft_actions(request(env)))
    assert rfi.to_role is Role.BUYER
    assert rfi.from_role is Role.PROJECT_MANAGER


def test_an_unauthorized_approval_asks_the_approver_for_a_valid_one() -> None:
    handoff = Handoff(
        role=Role.OWNER_REPRESENTATIVE,
        reason="no owner representative approval is on file",
        evidence_needed="an approval of the submittal by the owner representative",
        rule="R6",
    )
    failing = Finding(
        rule="authority.role.owner_representative",
        status=RuleStatus.FAIL,
        detail="no owner representative approval is on file",
        evidence=[
            Evidence(
                kind=EvidenceKind.POLICY,
                source="policies/alpha.yaml:41",
                quote="owner_representative",
            )
        ],
    )
    env = envelope(ToolName.CHECK_AUTHORITY, EnvelopeStatus.OK, [failing], [handoff])
    (approval,) = drafts_of(draft_actions(request(env)))
    assert approval.kind is DraftKind.APPROVAL_REQUEST
    assert approval.to_role is Role.OWNER_REPRESENTATIVE
    assert '[1] policy policies/alpha.yaml:41: "owner_representative"' in approval.body


def test_a_ready_verdict_drafts_one_release_letter_citing_every_rule() -> None:
    result = draft_actions(request(*ready_assessment()), verified_assessment=True)
    (letter,) = drafts_of(result)
    assert letter.kind is DraftKind.RELEASE_LETTER
    assert letter.to_role is Role.SUPPLIER
    assert letter.from_role is Role.BUYER
    assert [p.text.split(":")[0] for p in letter.points] == [r.value for r in RuleId]
    assert all(p.cites for p in letter.points)
    assert "release-to-manufacture authority" in letter.body
    assert PARTIAL not in letter.body
    assert result.confidence == pytest.approx(0.93)


def test_a_partial_release_letter_limits_the_scope_to_the_cited_authorization() -> None:
    result = draft_actions(request(*ready_assessment(partial=True)), verified_assessment=True)
    (letter,) = drafts_of(result)
    assert PARTIAL in letter.body
    assert f'"{R9_SCOPE}"' in letter.body


def test_the_release_letter_is_withheld_when_any_check_is_open() -> None:
    result = draft_actions(request(*ready_assessment(), open_note()), verified_assessment=True)
    kinds = [d.kind for d in drafts_of(result)]
    assert DraftKind.RELEASE_LETTER not in kinds
    (reason,) = DraftActionsResult.model_validate(result.result).withheld
    assert reason.startswith("Release letter withheld: ")
    assert "track_review_notes reports needs_human" in reason
    assert "notes.B.3 is unresolved" in reason
    assert "Release letter withheld" in result.summary


def test_the_release_letter_is_withheld_when_two_verdicts_are_given() -> None:
    result = draft_actions(request(*ready_assessment(), ready_verdict()), verified_assessment=True)
    assert drafts_of(result) == []
    assert "2 readiness verdicts were given" in result.summary


def test_a_blocked_verdict_never_yields_a_release_letter() -> None:
    handoff = Handoff(
        role=Role.ENGINEER_OF_RECORD,
        reason="Configuration differs from the approved submittal: main bus ampacity",
        evidence_needed="an approved resubmittal",
        rule="R5",
    )
    blocked = envelope(
        ToolName.CHECK_RELEASE_READINESS,
        EnvelopeStatus.BLOCKED,
        [MISMATCH.model_copy(update={"rule": "R5"})],
        [handoff],
    )
    result = draft_actions(request(blocked))
    kinds = [d.kind for d in drafts_of(result)]
    assert kinds == [DraftKind.RESUBMITTAL_REQUEST, DraftKind.APPROVAL_REQUEST]
    assert DraftActionsResult.model_validate(result.result).withheld == []


def test_nothing_to_draft_is_said_plainly() -> None:
    clean = envelope(
        ToolName.MATCH_CONFIGURATION,
        EnvelopeStatus.OK,
        [configuration_mismatch().findings[1]],
    )
    result = draft_actions(request(clean))
    assert drafts_of(result) == []
    assert result.summary.startswith("Nothing to draft")
    assert result.handoff is None


def test_the_output_is_an_ok_envelope_with_one_approval_hand_off_per_draft() -> None:
    result = draft_actions(request(configuration_mismatch(), open_note()))
    assert result.tool is ToolName.DRAFT_ACTIONS
    assert result.status is EnvelopeStatus.OK
    assert result.project_id == "ALPHA"
    assert result.package_id == "SWGR-A"
    assert result.synthetic_data is True
    assert len(result.handoffs) == len(drafts_of(result)) == 3
    assert all("not sent" in h.reason for h in result.handoffs)
    assert result.confidence_basis == ["deterministic_templates", "source_confidence_floor"]


def test_no_value_is_cited_that_the_inputs_do_not_carry() -> None:
    inputs = (configuration_mismatch(), open_note(), missing_submittal(), ready_verdict())
    for env in inputs:
        for draft in drafts_of(draft_actions(request(env))):
            known = evidence_in((env,))
            assert all(c in known for c in draft.citations)
            for citation in draft.citations:
                assert f'"{citation.quote}"' in draft.body


def test_envelopes_for_different_packages_are_refused() -> None:
    with pytest.raises(DraftInputError, match="same project and package"):
        draft_actions(request(configuration_mismatch(), ready_verdict(package="SWGR-B")))


def test_a_draft_cannot_be_drafted_from_again() -> None:
    drafted = draft_actions(request(configuration_mismatch()))
    with pytest.raises(DraftInputError, match="cannot be drafted from again"):
        draft_actions(request(drafted))


def test_hand_off_only_envelopes_cite_nothing_they_do_not_have() -> None:
    env = envelope(
        ToolName.RESOLVE_CONTROLLING_RECORDS, EnvelopeStatus.NEEDS_HUMAN, [], [MISSING_SUBMITTAL]
    )
    (rfi,) = drafts_of(draft_actions(request(env)))
    assert rfi.citations == []
    assert rfi.points[0].sources[0].status is None


def test_hand_off_wording_keeps_a_leading_name_or_tag() -> None:
    handoff = Handoff(
        role=Role.SUPPLIER,
        reason="quote Q-7731 does not state the clock basis",
        evidence_needed="Q-7731 Rev 1 stating what starts the clock",
        question="What starts the 30-36 week clock?",
        rule="R10",
    )
    env = envelope(ToolName.COMPUTE_RELEASE_WINDOW, EnvelopeStatus.NEEDS_HUMAN, [], [handoff])
    (rfi,) = drafts_of(draft_actions(request(env)))
    assert rfi.points[0].text == (
        "Quote Q-7731 does not state the clock basis. "
        "Needed: Q-7731 Rev 1 stating what starts the clock. "
        "Question: What starts the 30-36 week clock?"
    )
