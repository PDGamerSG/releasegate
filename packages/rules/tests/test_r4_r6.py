"""Release rules R4 to R6 on synthetic records, with and without the specialist outputs."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from pydantic import BaseModel

from releasegate_core.enums import (
    Disposition,
    EvidenceKind,
    PackageType,
    Role,
    RuleStatus,
    ToolName,
)
from releasegate_core.policy import Policy
from releasegate_core.records import (
    AuthorityEntry,
    Delegation,
    NoteClosure,
    PoRevision,
    ReviewNote,
    Stamp,
    SubmittalRevision,
)
from releasegate_rules.authority import check_authority
from releasegate_rules.checks import ApproverAuthorized, ConfigurationMatches, ReviewNotesClosed
from releasegate_rules.configuration import match_configuration
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.notes import track_review_notes
from releasegate_rules.registry import run_rule
from releasegate_rules.result import RuleResult

from . import authority_records as ar
from . import configuration_records as cr
from . import notes_records as nr
from .conftest import make_policy, make_records


def overall(results: Sequence[RuleResult]) -> RuleStatus:
    statuses = {r.status for r in results}
    for status in (RuleStatus.FAIL, RuleStatus.UNRESOLVED):
        if status in statuses:
            return status
    return RuleStatus.PASS


def codes(results: Sequence[RuleResult]) -> list[str]:
    return [r.code for r in results]


# --- R4: approved-as-noted notes closed ----------------------------------------------


def notes_context(
    notes: list[ReviewNote],
    closures: list[NoteClosure] | None = None,
    *,
    stamps: list[Stamp] | None = None,
    matrix: list[AuthorityEntry] | None = None,
    policy: Policy | None = None,
    tool_output: bool = False,
    **records: Any,
) -> RuleContext:
    package = make_records(
        package_id="SWBD-1",
        package_type=PackageType.SWITCHBOARD,
        submittal_revisions=records.pop("submittals", [nr.submittal("A", date(2026, 7, 20))]),
        stamps=stamps
        if stamps is not None
        else [nr.stamp("A", nr.REVIEWED, Disposition.APPROVED_AS_NOTED)],
        review_notes=notes,
        note_closures=closures or [],
        authority_entries=nr.MATRIX if matrix is None else matrix,
        **records,
    )
    policy = policy or make_policy()
    outputs: dict[ToolName, BaseModel] = {}
    if tool_output:
        controlling = resolve_controlling_records(package, policy)
        outputs[ToolName.TRACK_REVIEW_NOTES] = track_review_notes(package, controlling, policy)
    return RuleContext(records=package, policy=policy, outputs=outputs)


def r4(*args: Any, **kwargs: Any) -> tuple[RuleResult, ...]:
    return run_rule(ReviewNotesClosed(), notes_context(*args, **kwargs))


both_paths = pytest.mark.parametrize("tool_output", [False, True], ids=["computed", "tool5"])


@both_paths
def test_open_blocking_note_fails_and_asks_the_closer(tool_output: bool) -> None:
    (result,) = r4([nr.note("1", "rating")], tool_output=tool_output)
    assert (result.status, result.code) == (RuleStatus.FAIL, "R4.note_open")
    assert result.subject == "comments-a#1"
    assert result.evidence[0].doc_id == "comments-a"
    assert any(
        e.kind is EvidenceKind.POLICY and "notes.categories.blocking" in (e.source or "")
        for e in result.evidence
    )
    assert result.handoff is not None
    assert result.handoff.role is Role.ENGINEER_OF_RECORD
    assert "note 1 on revision A" in result.handoff.evidence_needed


@both_paths
def test_reply_keeping_the_note_open_then_authorized_closure(tool_output: bool) -> None:
    """Adversarial case 3: open by reply, then closed by the engineer of record's email."""
    kept = nr.closure(["1"], day=date(2026, 8, 20), closes=False, doc="email-open")
    (still_open,) = r4([nr.note("1", "rating")], [kept], tool_output=tool_output)
    assert (still_open.status, still_open.code) == (RuleStatus.FAIL, "R4.note_open")
    assert "email-open says the note is still open" in still_open.detail
    closed = nr.closure(["1"], day=date(2026, 8, 24), doc="email-close")
    (result,) = r4([nr.note("1", "rating")], [kept, closed], tool_output=tool_output)
    assert (result.status, result.code) == (RuleStatus.PASS, "R4.note_closed")
    assert result.handoff is None
    assert {"comments-a", "email-close", "alpha-authority-matrix"} <= {
        e.doc_id for e in result.evidence if e.doc_id
    }


def test_closure_by_the_supplier_leaves_the_note_open() -> None:
    (result,) = r4([nr.note("1", "rating")], [nr.closure(["1"], by=nr.SUPPLIER)])
    assert (result.status, result.code) == (RuleStatus.FAIL, "R4.note_open")
    assert "only the engineer of record may close" in result.detail


def test_partial_release_package_with_open_configuration_note_fails() -> None:
    """Adversarial case 6: an open configuration note holds the whole package."""
    text = "Controls interface does not match the sequence of operations. Revise."
    (result,) = r4([nr.note("1", "configuration", text)])
    assert (result.status, result.code) == (RuleStatus.FAIL, "R4.note_open")


@both_paths
def test_unsettled_closure_wording_is_unresolved(tool_output: bool) -> None:
    (result,) = r4(
        [nr.note("1", "rating")], [nr.closure(["1"], closes=None)], tool_output=tool_output
    )
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R4.closure_ambiguous")
    assert result.handoff is not None
    assert result.handoff.role is Role.ENGINEER_OF_RECORD
    assert result.handoff.question is not None
    assert result.handoff.question.startswith("Is note 1 on revision A")


@pytest.mark.parametrize(
    ("closure", "matrix", "role", "question"),
    [
        (nr.closure(["1"]), [], Role.PROJECT_MANAGER, None),
        (nr.closure(["1"], by="B. Zielinski"), None, Role.DOCUMENT_CONTROLLER, "Bram Zielinski"),
        (nr.closure(["1"], by=None), None, Role.DOCUMENT_CONTROLLER, None),
    ],
    ids=["no-matrix", "loose-name", "unreadable-closer"],
)
def test_closer_authority_that_cannot_be_confirmed_is_unresolved(
    closure: NoteClosure,
    matrix: list[AuthorityEntry] | None,
    role: Role,
    question: str | None,
) -> None:
    (result,) = r4([nr.note("1", "rating")], [closure], matrix=matrix)
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R4.closer_authority_unknown")
    assert result.handoff is not None
    assert result.handoff.role is role
    assert "email-closure" in result.handoff.evidence_needed
    if question is None:
        assert result.handoff.question is None
    else:
        assert result.handoff.question is not None
        assert question in result.handoff.question


def test_open_non_blocking_note_passes_and_cites_the_policy() -> None:
    (result,) = r4([nr.note("2", "nameplate", "Add the source designation to the nameplate.")])
    assert (result.status, result.code) == (RuleStatus.PASS, "R4.note_not_blocking")
    assert any(
        e.kind is EvidenceKind.POLICY and e.quote.startswith("notes.categories.non_blocking")
        for e in result.evidence
    )


def test_each_note_has_its_own_result() -> None:
    results = r4(
        [nr.note("1", "rating"), nr.note("2", "nameplate", "Nameplate font size.")],
        [nr.closure(["1"])],
    )
    assert codes(results) == ["R4.note_closed", "R4.note_not_blocking"]
    assert overall(results) is RuleStatus.PASS


def test_approved_as_noted_without_notes_on_file_is_unresolved() -> None:
    (result,) = r4([])
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R4.notes_missing")
    assert result.evidence[0].doc_id == "stamp-a"
    assert result.handoff is not None
    assert result.handoff.role is Role.DOCUMENT_CONTROLLER


def test_approved_review_without_notes_passes_citing_the_stamp() -> None:
    (result,) = r4([], stamps=[nr.stamp("A", nr.REVIEWED, Disposition.APPROVED)])
    assert (result.status, result.code) == (RuleStatus.PASS, "R4.no_notes")
    assert {e.doc_id for e in result.evidence} == {"stamp-a"}


def test_notes_on_a_superseded_revision_do_not_hold_the_new_review() -> None:
    results = r4(
        [nr.note("1", "rating", revision="A")],
        submittals=[nr.submittal("A", date(2026, 7, 1)), nr.submittal("B", date(2026, 7, 20))],
        stamps=[
            nr.stamp("A", date(2026, 7, 10), Disposition.REVISE_AND_RESUBMIT),
            nr.stamp("B", nr.REVIEWED, Disposition.APPROVED),
        ],
    )
    assert codes(results) == ["R4.no_notes"]
    assert "the note on an earlier revision is superseded" in results[0].detail


def test_without_a_review_there_are_no_notes_in_force() -> None:
    (result,) = r4([nr.note("1", "rating")], stamps=[])
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R4.no_review")
    assert result.handoff is not None


def test_blocking_note_without_a_revision_cannot_be_placed() -> None:
    (result,) = r4([nr.note("1", "rating", revision=None)])
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R4.note_unplaced")
    assert result.handoff is not None
    assert result.handoff.role is Role.DOCUMENT_CONTROLLER


def test_low_confidence_note_text_is_unresolved() -> None:
    blurred = nr.note("1", "nameplate", "Nameplate font size.")
    blurred = blurred.model_copy(
        update={"text": blurred.text.model_copy(update={"confidence": 0.4})}
    )
    (result,) = r4([blurred])
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R4.note_low_confidence")


def test_low_confidence_closure_does_not_close() -> None:
    closure = nr.closure(["1"])
    assert closure.closed_by is not None
    blurred = closure.model_copy(
        update={"closed_by": closure.closed_by.model_copy(update={"confidence": 0.5})}
    )
    (result,) = r4([nr.note("1", "rating")], [blurred])
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R4.closure_low_confidence")
    assert result.handoff is not None
    assert "email-closure" in result.handoff.evidence_needed


def test_rule_reads_the_tool_output_when_present() -> None:
    policy = make_policy()
    open_ctx = notes_context([nr.note("1", "rating")], tool_output=True, policy=policy)
    closed = notes_context([nr.note("1", "rating")], [nr.closure(["1"])], policy=policy)
    ctx = closed.model_copy(update={"outputs": open_ctx.outputs})
    (result,) = run_rule(ReviewNotesClosed(), ctx)
    assert result.code == "R4.note_open"


@pytest.mark.parametrize("stale", [False, True], ids=["wrong-type", "other-moment"])
def test_wrong_or_stale_tool_output_is_unresolved(stale: bool) -> None:
    ctx = notes_context([nr.note("1", "rating")], [nr.closure(["1"])])
    if stale:
        earlier = notes_context(
            [nr.note("1", "rating")], as_of=ctx.records.as_of - timedelta(days=1)
        )
        found = track_review_notes(
            earlier.records, resolve_controlling_records(earlier.records, ctx.policy), ctx.policy
        )
    else:
        found = resolve_controlling_records(ctx.records, ctx.policy)
    ctx = ctx.model_copy(update={"outputs": {ToolName.TRACK_REVIEW_NOTES: found}})
    (result,) = run_rule(ReviewNotesClosed(), ctx)
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R4.rule_error")


# --- R5: configuration match ---------------------------------------------------------


def config_context(
    pos: list[PoRevision],
    subs: list[SubmittalRevision] | None = None,
    stamps: list[Stamp] | None = None,
    *,
    policy: Policy | None = None,
    tool_output: bool = False,
) -> RuleContext:
    package = make_records(
        po_revisions=pos,
        submittal_revisions=subs if subs is not None else [cr.sub("B", date(2026, 7, 27), cr.BASE)],
        stamps=stamps if stamps is not None else [cr.stamp("B", cr.APPROVED)],
    )
    policy = policy or make_policy()
    outputs: dict[ToolName, BaseModel] = {}
    if tool_output:
        controlling = resolve_controlling_records(package, policy)
        outputs[ToolName.MATCH_CONFIGURATION] = match_configuration(package, controlling, policy)
    return RuleContext(records=package, policy=policy, outputs=outputs)


def r5(*args: Any, **kwargs: Any) -> tuple[RuleResult, ...]:
    return run_rule(ConfigurationMatches(), config_context(*args, **kwargs))


def by_subject(results: Sequence[RuleResult]) -> dict[str | None, RuleResult]:
    return {r.subject: r for r in results}


PO_BASE = cr.po("0", date(2026, 5, 4), cr.BASE)


@both_paths
def test_matching_configuration_passes_with_both_sides_cited(tool_output: bool) -> None:
    results = r5([PO_BASE], tool_output=tool_output)
    assert {r.code for r in results} == {"R5.attribute_match"}
    bus = by_subject(results)["main_bus_ampacity"]
    assert {e.doc_id for e in bus.evidence} == {"po-alpha-1001-r0", "sub-swgr-a-b"}
    assert bus.inputs["po_value"] == bus.inputs["submittal_value"] == "3200 A"
    assert "finish" not in by_subject(results)  # stated on neither side: no requirement


@both_paths
def test_differing_critical_attribute_fails(tool_output: bool) -> None:
    po = cr.po("0", date(2026, 5, 4), cr.with_(cr.BASE, interrupting_rating="100 kAIC"))
    results = r5([po], tool_output=tool_output)
    result = by_subject(results)["interrupting_rating"]
    assert (result.status, result.code) == (RuleStatus.FAIL, "R5.attribute_mismatch")
    assert {e.doc_id for e in result.evidence} == {"po-alpha-1001-r0", "sub-swgr-a-b"}
    assert result.handoff is not None
    assert result.handoff.role is Role.ENGINEER_OF_RECORD
    assert overall(results) is RuleStatus.FAIL


@both_paths
def test_critical_po_change_after_approval_fails(tool_output: bool) -> None:
    """Adversarial case 1: PO Rev 3 raises the main bus after Rev B was approved."""
    results = r5(cr.swgr_a_chain(), tool_output=tool_output)
    failing = {r.subject: r for r in results if r.status is RuleStatus.FAIL}
    assert set(failing) == {
        "change.main_bus_ampacity",
        "change.main_breaker_frame",
        "change.main_breaker_trip",
    }
    bus = failing["change.main_bus_ampacity"]
    assert bus.code == "R5.changed_after_approval"
    assert "changed from 3200 A to 4000 A by PO Rev 3 after the 2026-08-14 approval" in bus.detail
    assert {e.doc_id for e in bus.evidence} == {
        "po-alpha-1001-r2",
        "po-alpha-1001-r3",
        "sub-swgr-a-b",
        "stamp-b",
    }
    assert bus.handoff is not None
    assert "4000 A" in bus.handoff.evidence_needed
    assert "main_bus_ampacity" not in by_subject(results)  # reported once, as the change


@both_paths
def test_non_critical_po_change_after_approval_passes(tool_output: bool) -> None:
    """Adversarial case 2: only the delivery point changes after approval."""
    later = cr.po("1", date(2026, 9, 1), cr.with_(cr.BASE, ship_to="UPS room 2.06, level 2"))
    results = r5([PO_BASE, later], tool_output=tool_output)
    assert overall(results) is RuleStatus.PASS
    change = by_subject(results)["change.ship_to"]
    assert change.code == "R5.change_not_critical"
    assert {e.doc_id for e in change.evidence} == {"po-alpha-1001-r0", "po-alpha-1001-r1"}


def test_change_the_approved_submittal_already_shows_passes() -> None:
    bigger = cr.with_(cr.BASE, main_bus_ampacity="4000 A")
    results = r5(
        [PO_BASE, cr.po("1", date(2026, 9, 1), bigger)],
        [cr.sub("B", date(2026, 7, 27), bigger)],
    )
    assert by_subject(results)["change.main_bus_ampacity"].code == "R5.change_covered"
    assert overall(results) is RuleStatus.PASS


def test_critical_attribute_added_after_approval_that_the_submittal_omits_fails() -> None:
    without = cr.with_(cr.BASE, interrupting_rating=None)
    results = r5(
        [cr.po("0", date(2026, 5, 4), without), cr.po("1", date(2026, 9, 1), cr.BASE)],
        [cr.sub("B", date(2026, 7, 27), without)],
    )
    result = by_subject(results)["change.interrupting_rating"]
    assert (result.status, result.code) == (RuleStatus.FAIL, "R5.changed_after_approval")
    assert "added as 65 kA by PO Rev 1" in result.detail
    assert "does not state it" in result.detail


@pytest.mark.parametrize(
    ("po_values", "sub_values", "code", "role"),
    [
        (
            cr.BASE,
            cr.with_(cr.BASE, main_bus_ampacity=None),
            "R5.attribute_missing",
            Role.DOCUMENT_CONTROLLER,
        ),
        (cr.with_(cr.BASE, main_bus_ampacity=None), cr.BASE, "R5.attribute_missing", Role.BUYER),
        (
            cr.BASE,
            cr.with_(cr.BASE, interrupting_rating="65 kA SCCR"),
            "R5.attribute_unreadable",
            Role.DOCUMENT_CONTROLLER,
        ),
        (
            cr.BASE,
            cr.with_(cr.BASE, section_layout="Incoming main, three distribution sections, one tie"),
            "R5.attribute_review",
            Role.ENGINEER_OF_RECORD,
        ),
    ],
    ids=["missing-on-submittal", "missing-on-po", "wrong-kind", "wording"],
)
def test_attribute_that_cannot_be_compared_is_unresolved(
    po_values: dict[str, str], sub_values: dict[str, str], code: str, role: Role
) -> None:
    results = r5(
        [cr.po("0", date(2026, 5, 4), po_values)], [cr.sub("B", date(2026, 7, 27), sub_values)]
    )
    (result,) = [r for r in results if r.status is not RuleStatus.PASS]
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, code)
    assert result.evidence
    assert result.handoff is not None
    assert result.handoff.role is role
    assert overall(results) is RuleStatus.UNRESOLVED


def test_low_confidence_value_is_unresolved_even_when_it_matches() -> None:
    po = PO_BASE.model_copy(
        update={
            "attributes": {
                **PO_BASE.attributes,
                "main_bus_ampacity": PO_BASE.attributes["main_bus_ampacity"].model_copy(
                    update={"confidence": 0.5}
                ),
            }
        }
    )
    result = by_subject(r5([po]))["main_bus_ampacity"]
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R5.low_confidence")
    assert result.handoff is not None
    assert "po-alpha-1001-r0" in result.handoff.evidence_needed


def test_without_an_executed_po_or_a_reviewed_submittal_nothing_is_compared() -> None:
    unsigned = cr.po("0", date(2026, 5, 4), cr.BASE, executed=False)
    assert codes(r5([unsigned], stamps=[])) == ["R5.no_executed_po", "R5.no_approved_submittal"]


def test_nothing_stated_on_both_sides_is_unresolved() -> None:
    results = r5([cr.po("0", date(2026, 5, 4), {})], [cr.sub("B", date(2026, 7, 27), {})])
    assert codes(results) == ["R5.not_compared"]
    assert results[0].handoff is not None


def test_r5_reads_the_tool_output_and_rejects_a_wrong_type() -> None:
    policy = make_policy()
    differing = cr.po("0", date(2026, 5, 4), cr.with_(cr.BASE, main_bus_ampacity="4000 A"))
    other = config_context([differing], policy=policy, tool_output=True)
    ctx = config_context([PO_BASE], policy=policy)
    used = run_rule(ConfigurationMatches(), ctx.model_copy(update={"outputs": other.outputs}))
    assert overall(used) is RuleStatus.FAIL
    notes = track_review_notes(
        ctx.records, resolve_controlling_records(ctx.records, policy), policy
    )
    wrong = ctx.model_copy(update={"outputs": {ToolName.MATCH_CONFIGURATION: notes}})
    (result,) = run_rule(ConfigurationMatches(), wrong)
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R5.rule_error")


# --- R6: approver authority ----------------------------------------------------------


def authority_context(
    stamps: list[Stamp],
    *,
    matrix: list[AuthorityEntry] | None = None,
    delegations: list[Delegation] | None = None,
    value: Decimal | None = ar.VALUE,
    tool_output: bool = False,
    **records: Any,
) -> RuleContext:
    package = make_records(
        project_id="DELTA",
        package_id="GEN-D105",
        package_type=PackageType.GENERATOR,
        po_revisions=[ar.po(value)],
        submittal_revisions=[ar.submittal()],
        stamps=stamps,
        authority_entries=ar.MATRIX if matrix is None else matrix,
        delegations=delegations or [],
        **records,
    )
    policy = make_policy(project_id="DELTA", timezone="America/Chicago")
    outputs: dict[ToolName, BaseModel] = {}
    if tool_output:
        controlling = resolve_controlling_records(package, policy)
        outputs[ToolName.CHECK_AUTHORITY] = check_authority(package, controlling, policy)
    return RuleContext(records=package, policy=policy, outputs=outputs)


def r6(*args: Any, **kwargs: Any) -> tuple[RuleResult, ...]:
    return run_rule(ApproverAuthorized(), authority_context(*args, **kwargs))


@both_paths
def test_engineer_of_record_in_the_matrix_passes(tool_output: bool) -> None:
    results = r6([ar.stamp_by(ar.EOR)], tool_output=tool_output)
    assert codes(results) == ["R6.signer_authorized", "R6.role_approved"]
    approval, role = results
    assert approval.subject == "dt-510"
    assert {e.doc_id for e in approval.evidence} == {"dt-510", "delta-authority-matrix"}
    assert approval.inputs["authority_role"] == "engineer_of_record"
    assert role.subject == "role.engineer_of_record"
    assert any(e.kind is EvidenceKind.POLICY for e in role.evidence)


@both_paths
def test_delegation_that_ended_the_day_before_signing_fails(tool_output: bool) -> None:
    """Adversarial case 5."""
    expired = ar.delegation(date(2026, 6, 3), date(2026, 6, 16))
    results = r6([ar.stamp_by(ar.PE)], delegations=[expired], tool_output=tool_output)
    assert codes(results) == ["R6.signer_not_authorized", "R6.role_missing"]
    approval, role = results
    assert approval.status is role.status is RuleStatus.FAIL
    assert "delegation DEL-D105 ended on 2026-06-16, 1 day before the signature" in approval.detail
    assert any(e.doc_id == "del-d105" and e.quote == "2026-06-16" for e in approval.evidence)
    assert approval.handoff is not None
    assert approval.handoff.role is Role.ENGINEER_OF_RECORD
    assert role.handoff is not None
    assert role.handoff.role is Role.ENGINEER_OF_RECORD


def test_delegation_in_force_on_the_signing_date_passes() -> None:
    valid = ar.delegation(date(2026, 6, 3), date(2026, 6, 30))
    results = r6([ar.stamp_by(ar.PE)], delegations=[valid])
    assert overall(results) is RuleStatus.PASS
    assert results[0].inputs["authority_basis"] == "delegation"


def test_value_above_the_signers_limit_fails_and_an_unknown_value_is_unresolved() -> None:
    capped = [ar.row(ar.EOR, Role.ENGINEER_OF_RECORD, limit=500_000)]
    over = r6([ar.stamp_by(ar.EOR)], matrix=capped)
    assert codes(over) == ["R6.signer_not_authorized", "R6.role_missing"]
    unknown = r6([ar.stamp_by(ar.EOR)], matrix=capped, value=None)
    assert codes(unknown) == ["R6.value_unknown", "R6.role_unconfirmed"]
    assert unknown[0].handoff is not None
    assert unknown[0].handoff.role is Role.BUYER


def test_owner_furnished_package_without_the_owners_approval_fails() -> None:
    results = r6([ar.stamp_by(ar.EOR)], owner_furnished=True)
    roles = {r.subject: r for r in results if r.subject and r.subject.startswith("role.")}
    assert roles["role.engineer_of_record"].code == "R6.role_approved"
    missing = roles["role.owner_representative"]
    assert (missing.status, missing.code) == (RuleStatus.FAIL, "R6.role_missing")
    assert missing.handoff is not None
    assert missing.handoff.role is Role.OWNER_REPRESENTATIVE
    both = r6([ar.stamp_by(ar.EOR), ar.stamp_by(ar.OWNER, doc="dt-511")], owner_furnished=True)
    assert overall(both) is RuleStatus.PASS


@both_paths
def test_missing_matrix_is_unresolved(tool_output: bool) -> None:
    results = r6([ar.stamp_by(ar.EOR)], matrix=[], tool_output=tool_output)
    assert codes(results) == ["R6.no_matrix", "R6.role_unconfirmed"]
    assert results[0].handoff is not None
    assert results[0].handoff.role is Role.PROJECT_MANAGER
    assert overall(results) is RuleStatus.UNRESOLVED


def test_ambiguous_signer_identity_is_unresolved() -> None:
    (approval, _) = r6([ar.stamp_by("C. Lindqvist")])
    assert (approval.status, approval.code) == (RuleStatus.UNRESOLVED, "R6.identity_unclear")
    assert approval.handoff is not None
    assert approval.handoff.role is Role.DOCUMENT_CONTROLLER
    assert approval.handoff.question is not None
    assert "'Carys Lindqvist'" in approval.handoff.question


@pytest.mark.parametrize(
    ("stamp", "code"),
    [
        (ar.stamp_by(None), "R6.signer_unreadable"),
        (ar.stamp_by(ar.EOR, day=None), "R6.date_unknown"),
    ],
)
def test_unreadable_signer_or_date_is_unresolved(stamp: Stamp, code: str) -> None:
    approval = r6([stamp])[0]
    assert (approval.status, approval.code) == (RuleStatus.UNRESOLVED, code)
    assert approval.handoff is not None


def test_low_confidence_signer_is_unresolved_even_when_authorized() -> None:
    stamp = ar.stamp_by(ar.EOR)
    assert stamp.reviewer_name is not None
    blurred = stamp.model_copy(
        update={"reviewer_name": stamp.reviewer_name.model_copy(update={"confidence": 0.5})}
    )
    approval = r6([blurred])[0]
    assert (approval.status, approval.code) == (RuleStatus.UNRESOLVED, "R6.low_confidence")
    assert approval.evidence


def test_without_an_approval_or_a_matrix_both_are_asked_for() -> None:
    assert codes(r6([])) == ["R6.no_approval"]
    assert codes(r6([], matrix=[])) == ["R6.no_approval", "R6.no_matrix"]


def test_r6_reads_the_tool_output_and_rejects_a_wrong_type() -> None:
    expired = ar.delegation(date(2026, 6, 3), date(2026, 6, 16))
    other = authority_context([ar.stamp_by(ar.PE)], delegations=[expired], tool_output=True)
    valid = ar.delegation(date(2026, 6, 3), date(2026, 6, 30))
    ctx = authority_context([ar.stamp_by(ar.PE)], delegations=[valid])
    used = run_rule(ApproverAuthorized(), ctx.model_copy(update={"outputs": other.outputs}))
    assert overall(used) is RuleStatus.FAIL
    controlling = resolve_controlling_records(ctx.records, ctx.policy)
    wrong = ctx.model_copy(update={"outputs": {ToolName.CHECK_AUTHORITY: controlling}})
    (result,) = run_rule(ApproverAuthorized(), wrong)
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R6.rule_error")
