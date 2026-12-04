"""track_review_notes: blocking, lifecycle, closure linking and closer authority. Synthetic."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from releasegate_core.enums import Disposition, RuleStatus
from releasegate_rules.notes import NoteStatus, ResponseUse, classify

from .conftest import make_policy
from .notes_records import (
    REVIEWED,
    closure,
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
    assert classify(note("1", None), policy) == (
        True,
        "notes.unknown_category_blocks (no category)",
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


def test_closure_closes_the_note() -> None:
    result = run([note("1", "rating")], [closure(["1"])])
    tracked = only(result.notes)
    assert tracked.status is NoteStatus.CLOSED
    assert tracked.detail.endswith("closed by Bram Zielinski on 2026-08-24")
    assert {e.doc_id for e in tracked.evidence} == {"comments-a", "email-closure"}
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
