"""track_review_notes: blocking, lifecycle, closure linking and closer authority. Synthetic."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime

from releasegate_core.enums import Disposition, Role, RuleStatus
from releasegate_rules.notes import NoteStatus, ResponseUse, classify

from .conftest import make_policy
from .notes_records import (
    EOR,
    PE,
    REVIEWED,
    SUPPLIER,
    closure,
    delegation,
    entry,
    note,
    run,
    stamp,
    submittal,
)


def only[T](items: Sequence[T]) -> T:
    assert len(items) == 1
    return items[0]


# --- Blocking ------------------------------------------------------------------------


def test_blocking_keyword_decides_before_category() -> None:
    policy = make_policy(notes={"blocking_keywords": ["kaic"]})
    blocking, basis = classify(note("1", "editorial", "Revise KAIC rating."), policy)
    assert blocking
    assert basis == "notes.blocking_keywords: kaic"


def test_keyword_matches_whole_words_only() -> None:
    policy = make_policy(notes={"blocking_keywords": ["bus"]})
    blocking, _ = classify(note("1", "editorial", "Fix the busbar label typo."), policy)
    assert not blocking


def test_multi_word_keyword_matches_the_phrase() -> None:
    policy = make_policy(notes={"blocking_keywords": ["short circuit"]})
    blocking, basis = classify(note("1", "editorial", "Add short  circuit data."), policy)
    assert blocking
    assert basis == "notes.blocking_keywords: short circuit"


def test_blocking_and_non_blocking_categories() -> None:
    policy = make_policy()
    assert classify(note("1", "Rating"), policy) == (True, "notes.categories.blocking: rating")
    assert classify(note("1", "editorial"), policy) == (
        False,
        "notes.categories.non_blocking: editorial",
    )


def test_unknown_or_missing_category_blocks() -> None:
    policy = make_policy()
    assert classify(note("1", "aesthetics"), policy) == (
        True,
        "notes.unknown_category_blocks (category 'aesthetics')",
    )
    assert classify(note("1", None, "Please confirm."), policy) == (
        True,
        "notes.unknown_category_blocks (no category)",
    )


def test_an_uncategorized_note_takes_its_category_from_its_wording() -> None:
    beta = make_policy(
        notes={
            "categories": {
                "blocking": ["rating", "configuration"],
                "non_blocking": ["dimensional", "editorial"],
            }
        }
    )
    lineup = "Sheet E-102: Overall lineup length differs from the room drawing by 150 mm."
    assert classify(note("1", None, lineup), beta) == (
        False,
        "notes.categories.non_blocking: dimensional (no category printed; inferred from 'length')",
    )
    assert classify(note("2", None, "Revision cloud missing on sheet E-101."), beta) == (
        False,
        "notes.categories.non_blocking: editorial (no category printed; inferred from "
        "'revision cloud')",
    )


def test_any_blocking_cue_in_an_uncategorized_note_blocks() -> None:
    beta = make_policy(
        notes={
            "categories": {
                "blocking": ["rating", "configuration"],
                "non_blocking": ["dimensional", "nameplate"],
            }
        }
    )
    blocking, basis = classify(note("1", None, "Nameplate shows the breaker at 2500AT."), beta)
    assert blocking
    assert basis.startswith("notes.categories.blocking: rating")
    blocking, basis = classify(
        note("2", None, "The bypass cabinet arrangement does not match the one-line."), beta
    )
    assert blocking
    assert basis.startswith("notes.categories.blocking: configuration")


def test_an_inferred_category_the_policy_does_not_list_blocks() -> None:
    policy = make_policy(
        notes={"categories": {"blocking": ["rating"], "non_blocking": ["editorial"]}}
    )
    blocking, basis = classify(note("1", None, "Overall height differs by 40 mm."), policy)
    assert blocking
    assert basis.startswith("notes.unknown_category_blocks (category 'dimensional'")


def test_a_printed_category_is_never_replaced_by_one_inferred() -> None:
    policy = make_policy(
        notes={"categories": {"blocking": ["rating"], "non_blocking": ["editorial"]}}
    )
    assert classify(note("1", "aesthetics", "Revision cloud missing."), policy) == (
        True,
        "notes.unknown_category_blocks (category 'aesthetics')",
    )


def test_non_blocking_keyword_lets_an_uncategorized_note_through() -> None:
    policy = make_policy(notes={"non_blocking_keywords": ["typo"]})
    assert classify(note("1", None, "Typo in title block."), policy) == (
        False,
        "notes.non_blocking_keywords: typo",
    )


def test_blocking_category_beats_a_non_blocking_keyword() -> None:
    policy = make_policy(notes={"non_blocking_keywords": ["typo"]})
    blocking, _ = classify(note("1", "rating", "Typo: 2500AT should be 3000AT."), policy)
    assert blocking


def test_extractor_marked_blocking_stays_blocking() -> None:
    policy = make_policy(notes={"non_blocking_keywords": ["typo"]})
    blocking, basis = classify(note("1", None, "Typo in rating.", blocking=True), policy)
    assert blocking
    assert basis.startswith("marked release-blocking on extraction")


def test_project_policy_can_make_dimensional_notes_non_blocking() -> None:
    beta = make_policy(
        notes={"categories": {"blocking": ["rating"], "non_blocking": ["dimensional"]}}
    )
    result = run([note("1", "dimensional", "Show the 42 in. clearance.")], policy=beta)
    tracked = only(result.notes)
    assert not tracked.blocking
    assert tracked.status is NoteStatus.OPEN
    assert result.status is RuleStatus.PASS


# --- Lifecycle -----------------------------------------------------------------------


def test_note_without_response_is_open_and_fails() -> None:
    result = run([note("1", "rating")])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.OPEN
    assert tracked.detail.endswith("is open: no response")
    assert result.blocking_open == [tracked]
    assert result.status is RuleStatus.FAIL


def test_engineer_of_record_closes_the_note() -> None:
    result = run([note("1", "rating")], [closure(["1"])])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.CLOSED
    assert tracked.detail.endswith("closed by Bram Zielinski on 2026-08-24 as engineer of record")
    assert {e.doc_id for e in tracked.evidence} == {
        "comments-a",
        "email-closure",
        "alpha-authority-matrix",
    }
    assert result.status is RuleStatus.PASS


def test_reply_that_keeps_the_note_open_does_not_close_it() -> None:
    result = run([note("1", "rating")], [closure(["1"], closes=False)])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.OPEN
    assert "still open by Bram Zielinski" in tracked.detail
    assert result.status is RuleStatus.FAIL


def test_note_reopened_after_closure_is_open() -> None:
    result = run(
        [note("1", "rating")],
        [
            closure(["1"], day=date(2026, 8, 10), doc="email-close"),
            closure(["1"], day=date(2026, 8, 20), closes=False, doc="email-reopen"),
        ],
    )
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.OPEN
    assert "email-reopen" in tracked.detail


def test_closure_after_a_reopening_closes_it() -> None:
    result = run(
        [note("1", "rating")],
        [
            closure(["1"], day=date(2026, 8, 10), closes=False, doc="email-open"),
            closure(["1"], day=date(2026, 8, 20), doc="email-close"),
        ],
    )
    assert only(result.notes).status is NoteStatus.CLOSED


def test_same_day_responses_that_disagree_are_unclear() -> None:
    result = run(
        [note("1", "rating")],
        [closure(["1"], doc="email-a"), closure(["1"], closes=False, doc="email-b")],
    )
    assert only(result.notes).status is NoteStatus.UNCLEAR
    assert result.status is RuleStatus.UNRESOLVED


def test_unsettled_wording_is_unclear() -> None:
    result = run([note("1", "rating")], [closure(["1"], closes=None)])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.UNCLEAR
    assert only(tracked.responses).use is ResponseUse.UNCLEAR


def test_open_non_blocking_note_does_not_fail() -> None:
    result = run([note("2", "nameplate", "Nameplate font size.")])
    assert only(result.notes).status is NoteStatus.OPEN
    assert result.status is RuleStatus.PASS


def test_notes_on_an_earlier_revision_are_superseded() -> None:
    result = run(
        [note("1", "rating", revision="A"), note("1", "rating", revision="B")],
        [closure(["1"], revision="B")],
        submittals=[submittal("A", date(2026, 7, 1)), submittal("B", date(2026, 7, 20))],
        stamps=[
            stamp("A", date(2026, 7, 10), Disposition.REVISE_AND_RESUBMIT),
            stamp("B", REVIEWED, Disposition.APPROVED_AS_NOTED),
        ],
    )
    statuses = {n.revision: n.status for n in result.notes}
    assert statuses == {"A": NoteStatus.SUPERSEDED, "B": NoteStatus.CLOSED}
    assert [n.revision for n in result.current] == ["B"]
    assert result.status is RuleStatus.PASS


def test_note_on_an_unreviewed_later_revision_is_not_superseded() -> None:
    result = run(
        [note("1", "rating", revision="B")],
        submittals=[
            submittal("A", date(2026, 7, 1)),
            submittal("B", date(2026, 8, 1)),
            submittal("C", date(2026, 9, 1)),
        ],
        stamps=[stamp("A", REVIEWED, Disposition.APPROVED_AS_NOTED)],
    )
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.UNCLEAR
    assert "revision B is not a revision on file" in tracked.detail


def test_note_without_a_revision_cannot_be_placed() -> None:
    result = run([note("1", "rating", revision=None)])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.UNCLEAR
    assert "does not say which revision" in tracked.detail
    assert result.status is RuleStatus.UNRESOLVED


def test_no_review_stamp_means_no_notes_in_force() -> None:
    result = run([note("1", "rating")], stamps=[])
    assert result.reviewed_revision is None
    assert result.status is RuleStatus.UNRESOLVED
    assert result.problems == ["no submittal revision has a review stamp, so no notes are in force"]


# --- Linking closure evidence ----------------------------------------------------------


def test_closure_names_the_note_in_its_own_words() -> None:
    result = run([note("1", "rating")], [closure(["Comment #1"])])
    assert only(result.notes).status is NoteStatus.CLOSED


def test_closure_for_another_note_or_revision_is_not_linked() -> None:
    result = run(
        [note("1", "rating")],
        [closure(["2"], doc="email-2"), closure(["1"], revision="B", doc="email-b")],
    )
    tracked = only(result.notes)
    assert tracked.responses == []
    assert tracked.status is NoteStatus.OPEN


def test_closure_for_another_submittal_is_not_linked() -> None:
    other = closure(["1"]).model_copy(update={"submittal_number": "26 24 16-002"})
    assert only(run([note("1", "rating")], [other]).notes).responses == []


def test_notes_for_another_submittal_are_ignored() -> None:
    stray = note("9", "rating").model_copy(update={"submittal_number": "26 24 16-002"})
    assert run([stray]).notes == []


def test_partial_closure_does_not_close() -> None:
    result = run([note("1", "rating")], [closure(["1"], full=False)])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.OPEN
    assert "addresses only part of the note" in tracked.detail


def test_closure_of_several_notes_must_say_each_is_resolved() -> None:
    notes = [note("1", "rating"), note("2", "coordination", "Add TCC.")]
    unclear = run(notes, [closure(["1", "2"])])
    assert {n.status for n in unclear.notes} == {NoteStatus.UNCLEAR}
    closed = run(notes, [closure(["1", "2"], full=True)])
    assert {n.status for n in closed.notes} == {NoteStatus.CLOSED}


def test_closure_dated_before_the_review_does_not_count() -> None:
    result = run([note("1", "rating")], [closure(["1"], day=date(2026, 7, 30))])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.OPEN
    assert "before the review on 2026-07-31" in tracked.detail


def test_closure_after_as_of_does_not_count() -> None:
    result = run([note("1", "rating")], [closure(["1"], day=date(2026, 12, 10))])
    assert only(result.notes).status is NoteStatus.OPEN
    assert "after as_of" in only(result.notes).detail


def test_send_time_is_read_in_the_project_zone() -> None:
    # 20:00 UTC on 30 July is 01:30 on 31 July in Kolkata, the day of the review.
    sent = datetime(2026, 7, 30, 20, 0, tzinfo=UTC)
    result = run([note("1", "rating")], [closure(["1"], day=None, at=sent)])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.CLOSED
    assert only(tracked.responses).day == date(2026, 7, 31)


def test_undated_closure_is_unclear() -> None:
    result = run([note("1", "rating")], [closure(["1"], day=None)])
    assert only(result.notes).status is NoteStatus.UNCLEAR


def test_undated_responses_that_disagree_are_unclear() -> None:
    result = run(
        [note("1", "rating")],
        [closure(["1"], day=None, doc="email-a"), closure(["1"], closes=False, doc="email-b")],
    )
    assert only(result.notes).status is NoteStatus.UNCLEAR


# --- Closer authority -------------------------------------------------------------------


def test_closure_by_the_supplier_does_not_close_the_note() -> None:
    result = run([note("1", "rating")], [closure(["1"], by=SUPPLIER)])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.OPEN
    response = only(tracked.responses)
    assert response.use is ResponseUse.REJECTED
    assert response.reason == (
        "Ines Halvorsen is not in the authority matrix and no delegation names them; only "
        "the engineer of record may close a release-blocking note"
    )
    assert result.status is RuleStatus.FAIL


def test_closure_by_a_role_outside_closure_roles_does_not_close() -> None:
    result = run([note("1", "rating")], [closure(["1"], by=PE)])
    response = only(only(result.notes).responses)
    assert response.use is ResponseUse.REJECTED
    assert "held authority only as project engineer" in response.reason


def test_policy_can_let_the_project_engineer_close() -> None:
    policy = make_policy(notes={"closure_roles": ["engineer_of_record", "project_engineer"]})
    result = run([note("1", "rating")], [closure(["1"], by=PE)], policy=policy)
    assert only(result.notes).status is NoteStatus.CLOSED


def test_delegated_engineer_of_record_authority_closes() -> None:
    result = run(
        [note("1", "rating")],
        [closure(["1"], by=PE)],
        delegations=[delegation(date(2026, 8, 17), date(2026, 8, 28))],
    )
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.CLOSED
    assert tracked.detail.endswith("as engineer of record")
    assert "del-a12" in {e.doc_id for e in tracked.evidence}


def test_expired_delegation_does_not_close() -> None:
    result = run(
        [note("1", "rating")],
        [closure(["1"], by=PE)],
        delegations=[delegation(date(2026, 8, 3), date(2026, 8, 14))],
    )
    assert only(result.notes).status is NoteStatus.OPEN


def test_closer_outside_the_matrix_window_does_not_close() -> None:
    later = [entry(EOR, Role.ENGINEER_OF_RECORD, start=date(2026, 9, 1))]
    result = run([note("1", "rating")], [closure(["1"])], matrix=later)
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.OPEN
    assert "in force only from 2026-09-01" in tracked.detail


def test_missing_matrix_leaves_the_note_unclear() -> None:
    result = run([note("1", "rating")], [closure(["1"])], matrix=[])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.UNCLEAR
    assert "no authority matrix is on file" in tracked.detail
    assert result.status is RuleStatus.UNRESOLVED


def test_loose_name_match_leaves_the_note_unclear() -> None:
    result = run([note("1", "rating")], [closure(["1"], by="B. Zielinski")])
    assert only(result.notes).status is NoteStatus.UNCLEAR


def test_unreadable_closer_leaves_the_note_unclear() -> None:
    result = run([note("1", "rating")], [closure(["1"], by=None)])
    assert only(result.notes).status is NoteStatus.UNCLEAR


def test_later_still_open_reply_from_anyone_reopens() -> None:
    result = run(
        [note("1", "rating")],
        [
            closure(["1"], day=date(2026, 8, 20), doc="email-eor"),
            closure(["1"], by=SUPPLIER, day=date(2026, 8, 25), closes=False, doc="email-sup"),
        ],
    )
    assert only(result.notes).status is NoteStatus.OPEN
