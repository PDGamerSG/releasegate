"""Builders for track_review_notes tests: one synthetic switchboard on project Alpha."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from releasegate_core.enums import AuthorityAction, Disposition, PackageType, Role
from releasegate_core.policy import Policy
from releasegate_core.records import (
    AuthorityEntry,
    ClosureSource,
    Delegation,
    Grounded,
    NoteClosure,
    ReviewNote,
    Stamp,
    SubmittalRevision,
)
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.notes import NotesResult, track_review_notes

from .conftest import cite, make_policy, make_records

EOR = "Bram Zielinski"
PE = "Nikhil Deverell"
SUPPLIER = "Ines Halvorsen"
SUBMITTAL = "26 24 13-001"
REVIEWED = date(2026, 7, 31)


def g[T](value: T, quote: str, doc: str) -> Grounded[T]:
    return Grounded[T](value=value, evidence=cite(quote, doc_id=doc))


def entry(name: str, role: Role, *, start: date | None = None) -> AuthorityEntry:
    doc = "alpha-authority-matrix"
    return AuthorityEntry(
        doc_id=doc,
        person_name=g(name, name, doc),
        role=g(role, role.value, doc),
        actions=[AuthorityAction.APPROVE_SUBMITTAL],
        effective_date=g(start, start.isoformat(), doc) if start else None,
    )


MATRIX = [entry(EOR, Role.ENGINEER_OF_RECORD), entry(PE, Role.PROJECT_ENGINEER)]


def delegation(start: date, end: date, *, to: str = PE) -> Delegation:
    doc = "del-a12"
    return Delegation(
        doc_id=doc,
        reference=g("DEL-A12", "DEL-A12", doc),
        from_person=g(EOR, EOR, doc),
        to_person=g(to, to, doc),
        role=g(Role.ENGINEER_OF_RECORD, "engineer of record", doc),
        start_date=g(start, start.isoformat(), doc),
        end_date=g(end, end.isoformat(), doc),
        actions=[AuthorityAction.APPROVE_SUBMITTAL],
    )


def submittal(rev: str, day: date) -> SubmittalRevision:
    doc = f"sub-swbd-1-{rev.lower()}"
    return SubmittalRevision(
        doc_id=doc,
        submittal_number=g(SUBMITTAL, SUBMITTAL, doc),
        revision=g(rev, f"Rev {rev}", doc),
        revision_date=g(day, day.isoformat(), doc),
    )


def stamp(rev: str, day: date, disposition: Disposition) -> Stamp:
    doc = f"stamp-{rev.lower()}"
    return Stamp(
        doc_id=doc,
        submittal_number=g(SUBMITTAL, SUBMITTAL, doc),
        applies_to_revision=g(rev, f"Rev {rev}", doc),
        disposition=g(disposition, disposition.value, doc),
        reviewer_name=g(EOR, EOR, doc),
        stamp_date=g(day, day.isoformat(), doc),
    )


def note(
    number: str,
    category: str | None,
    text: str = "Main breaker trip is shown as 2500AT. Revise to 3000AT.",
    *,
    revision: str | None = "A",
    blocking: bool = False,
) -> ReviewNote:
    doc = f"comments-{(revision or 'x').lower()}"
    return ReviewNote(
        doc_id=doc,
        submittal_number=SUBMITTAL,
        revision=revision,
        note_number=number,
        text=g(text, text, doc),
        category=category,
        blocking=blocking,
        classification_basis="extractor default",
    )


def closure(
    numbers: list[str],
    by: str | None = EOR,
    day: date | None = date(2026, 8, 24),
    *,
    closes: bool | None = True,
    full: bool | None = None,
    revision: str | None = "A",
    at: datetime | None = None,
    doc: str = "email-closure",
) -> NoteClosure:
    return NoteClosure(
        doc_id=doc,
        submittal_number=SUBMITTAL,
        revision=revision,
        note_numbers=numbers,
        closes=closes,
        closed_by=g(by, by, doc) if by else None,
        closure_date=g(day, day.isoformat(), doc) if day else None,
        closed_at=g(at, at.isoformat(), doc) if at else None,
        full_coverage=full,
        source=ClosureSource.EMAIL,
        statement=g("Comment resolved.", "Comment resolved.", doc),
    )


def run(
    notes: list[ReviewNote],
    closures: list[NoteClosure] | None = None,
    *,
    stamps: list[Stamp] | None = None,
    submittals: list[SubmittalRevision] | None = None,
    matrix: list[AuthorityEntry] | None = None,
    policy: Policy | None = None,
    **records: Any,
) -> NotesResult:
    package = make_records(
        package_id="SWBD-1",
        package_type=PackageType.SWITCHBOARD,
        submittal_revisions=submittals or [submittal("A", date(2026, 7, 20))],
        stamps=stamps
        if stamps is not None
        else [stamp("A", REVIEWED, Disposition.APPROVED_AS_NOTED)],
        review_notes=notes,
        note_closures=closures or [],
        authority_entries=MATRIX if matrix is None else matrix,
        **records,
    )
    policy = policy or make_policy()
    return track_review_notes(package, resolve_controlling_records(package, policy), policy)
