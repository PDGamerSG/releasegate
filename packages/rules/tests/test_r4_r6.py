"""Release rules R4 to R6 on synthetic records, with and without the specialist outputs."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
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
from releasegate_core.records import AuthorityEntry, NoteClosure, ReviewNote, Stamp
from releasegate_rules.checks import ReviewNotesClosed
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.notes import track_review_notes
from releasegate_rules.registry import run_rule
from releasegate_rules.result import RuleResult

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
