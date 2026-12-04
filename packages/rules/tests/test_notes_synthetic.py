"""track_review_notes over the synthetic dev projects, built from their label facts.

Only the dev split (eval/splits.yaml) is used here. Notes, stamps and note responses come
from the generator's labels, the values a perfect extraction would read. The authority
matrix comes from each project's synthetic workbook, read cell by cell, because the
labels record only its row count. Each project's own policy file classifies the notes.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from releasegate_core.enums import AuthorityAction, PackageType, Role, RuleStatus
from releasegate_core.evidence import Evidence
from releasegate_core.policy import Policy, load_policy
from releasegate_core.records import (
    AuthorityEntry,
    ClosureSource,
    Grounded,
    NoteClosure,
    PackageRecords,
    ReviewNote,
    Stamp,
    SubmittalRevision,
)
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.notes import NotesResult, NoteStatus, ResponseUse, track_review_notes

openpyxl = pytest.importorskip("openpyxl")

ROOT = Path(__file__).resolve().parents[3]
LABELS = ROOT / "data" / "labels"
SYNTHETIC = ROOT / "data" / "synthetic"
POLICIES = ROOT / "policies"
DEV_PROJECTS = ("ALPHA", "BETA", "DELTA")
TYPES = {
    "SWGR": PackageType.SWITCHGEAR,
    "SWBD": PackageType.SWITCHBOARD,
    "XFMR": PackageType.TRANSFORMER,
    "GEN": PackageType.GENERATOR,
    "UPS": PackageType.UPS,
    "ATS": PackageType.ATS,
    "PDU": PackageType.PDU,
}
ACTIONS = {
    "Approve submittals": AuthorityAction.APPROVE_SUBMITTAL,
    "Release to manufacture": AuthorityAction.RELEASE_TO_MANUFACTURE,
    "Early release": AuthorityAction.EARLY_RELEASE,
    "Approve PO changes": AuthorityAction.APPROVE_CHANGE_ORDER,
}


def g[T](value: T, quote: str, doc: str) -> Grounded[T]:
    sha = hashlib.sha256(doc.encode()).hexdigest()
    return Grounded[T](value=value, evidence=Evidence(doc_id=doc, sha256=sha, page=1, quote=quote))


def matrix(project: str) -> list[AuthorityEntry]:
    path = next((SYNTHETIC / project / "project").glob(f"{project}_authority_matrix_*.xlsx"))
    sheet = openpyxl.load_workbook(path, read_only=True).worksheets[0]
    rows = list(sheet.iter_rows(values_only=True))
    start = next(i for i, r in enumerate(rows) if r and r[0] == "Name")
    header = [str(c) for c in rows[start]]
    doc = "authority-matrix"
    entries: list[AuthorityEntry] = []
    for raw in rows[start + 1 :]:
        cells = dict(zip(header, raw, strict=False))
        if not cells.get("Name"):
            continue
        name, role = str(cells["Name"]), str(cells["Role"])
        types = [PackageType(t.strip()) for t in str(cells["Package types"]).split(",")]
        limit = cells["Value limit (USD)"]
        begins = cells["Effective from"]
        ends = cells["Effective to"]
        entries.append(
            AuthorityEntry(
                doc_id=doc,
                person_name=g(name, name, doc),
                role=g(Role(role.replace(" ", "_")), role, doc),
                package_types=types,
                actions=[a for column, a in ACTIONS.items() if cells.get(column) == "Y"],
                value_limit=g(Decimal(str(limit)), str(limit), doc)
                if isinstance(limit, int | float)
                else None,
                effective_date=g(begins.date(), str(begins), doc)
                if isinstance(begins, datetime)
                else None,
                end_date=g(ends.date(), str(ends), doc) if isinstance(ends, datetime) else None,
            )
        )
    return entries


def records_for(project: str, scenario: dict[str, Any]) -> PackageRecords:
    tag = scenario["package_tag"]
    match = re.match(r"[A-Z]+", tag)
    assert match is not None
    subs: list[SubmittalRevision] = []
    stamps: list[Stamp] = []
    notes: list[ReviewNote] = []
    closures: list[NoteClosure] = []
    seen: set[tuple[str, str]] = set()
    for document in scenario["documents"]:
        kind, doc, facts = document["doc_type"], document["doc_id"], document["facts"]
        if (kind, doc) in seen or document.get("duplicate_of"):
            continue
        seen.add((kind, doc))
        if kind == "submittal":
            number = facts["submittal_number"]
            subs.append(
                SubmittalRevision(
                    doc_id=doc,
                    submittal_number=g(number, number, doc),
                    revision=g(facts["revision"], facts["revision"], doc),
                    revision_date=g(date.fromisoformat(facts["issued"]), facts["issued"], doc),
                )
            )
            if facts.get("stamp_revision") and facts.get("reviewed_on"):
                stamps.append(
                    Stamp(
                        doc_id=f"{doc}-stamp",
                        submittal_number=g(number, number, doc),
                        applies_to_revision=g(facts["stamp_revision"], "stamp", doc),
                        reviewer_name=g(facts["reviewer"], facts["reviewer"], doc),
                        stamp_date=g(
                            date.fromisoformat(facts["reviewed_on"]), facts["reviewed_on"], doc
                        ),
                    )
                )
        elif kind == "review_comments":
            numbers = sorted({k.split(".")[1] for k in facts if k.startswith("note.")})
            for n in numbers:
                text = facts[f"note.{n}.text"]
                notes.append(
                    ReviewNote(
                        doc_id=doc,
                        submittal_number=facts["submittal_number"],
                        revision=facts["revision"],
                        note_number=n,
                        text=g(text, text, doc),
                        category=facts[f"note.{n}.category"],
                        blocking=False,
                        classification_basis="not classified on extraction",
                    )
                )
        elif kind == "email" and facts.get("kind") == "note_closure":
            sent = datetime.fromisoformat(facts["sent"])
            closures.append(
                NoteClosure(
                    doc_id=doc,
                    revision=facts["revision"],
                    note_numbers=[facts["note"]],
                    closes={"yes": True, "no": False}.get(facts["closes"]),
                    closed_by=g(facts["sender"], facts["sender"], doc),
                    closed_at=g(sent, facts["sent"], doc),
                    source=ClosureSource.EMAIL,
                )
            )
    return PackageRecords(
        project_id=project,
        package_id=tag,
        package_type=TYPES[match.group()],
        as_of=datetime(2026, 12, 7, tzinfo=UTC),
        synthetic_data=True,
        submittal_revisions=subs,
        stamps=stamps,
        review_notes=notes,
        note_closures=closures,
        authority_entries=matrix(project),
    )


def policy_for(project: str) -> Policy:
    return load_policy(POLICIES / f"{project.lower()}.yaml")


def track(project: str, tag: str) -> NotesResult:
    data = json.loads((LABELS / f"{project}.json").read_text())
    scenario = next(s for s in data["scenarios"] if s["package_tag"] == tag)
    records = records_for(project, scenario)
    policy = policy_for(project)
    return track_review_notes(records, resolve_controlling_records(records, policy), policy)


def statuses(result: NotesResult) -> dict[tuple[str | None, str], NoteStatus]:
    return {(n.revision, n.note_number): n.status for n in result.notes}


def test_alpha_swbd_1_rating_note_kept_open_by_the_engineer_of_record() -> None:
    # Adversarial case 3: the engineer's reply says comment 1 is still open.
    result = track("ALPHA", "SWBD-1")
    assert statuses(result) == {("A", "1"): NoteStatus.OPEN, ("A", "2"): NoteStatus.OPEN}
    assert [n.note_number for n in result.blocking_open] == ["1"]
    response = result.notes[0].responses[0]
    assert response.use is ResponseUse.KEEPS_OPEN
    assert response.by == "Bram Zielinski"
    assert result.status is RuleStatus.FAIL


def test_alpha_gen_1_coordination_note_closed_by_email() -> None:
    result = track("ALPHA", "GEN-1")
    assert statuses(result) == {("A", "1"): NoteStatus.CLOSED}
    assert result.notes[0].responses[0].day == date(2026, 7, 8)
    assert result.status is RuleStatus.PASS


def test_alpha_ups_1_editorial_and_nameplate_notes_do_not_block() -> None:
    result = track("ALPHA", "UPS-1")
    assert all(not n.blocking for n in result.notes)
    assert result.status is RuleStatus.PASS


def test_alpha_swgr_a_rev_a_notes_are_superseded_by_rev_b() -> None:
    result = track("ALPHA", "SWGR-A")
    assert set(statuses(result).values()) == {NoteStatus.SUPERSEDED}
    assert result.reviewed_revision == "B"
    assert result.status is RuleStatus.PASS


def test_delta_ups_d106_rating_note_closed_in_chicago_time() -> None:
    result = track("DELTA", "UPS-D106")
    assert statuses(result) == {("A", "1"): NoteStatus.CLOSED}
    assert result.notes[0].responses[0].by == "Carys Lindqvist"
    assert result.status is RuleStatus.PASS


def test_delta_xfmr_d111_rev_a_note_is_superseded() -> None:
    result = track("DELTA", "XFMR-D111")
    assert statuses(result) == {("A", "1"): NoteStatus.SUPERSEDED}
    assert result.reviewed_revision == "B"


def test_beta_swgr_b1_dimensional_note_does_not_block_under_the_beta_policy() -> None:
    result = track("BETA", "SWGR-B1")
    assert all(not n.blocking for n in result.notes)
    assert result.status is RuleStatus.PASS


@pytest.mark.parametrize(
    ("project", "tag"),
    [("ALPHA", "SWGR-B"), ("BETA", "UPS-B1"), ("DELTA", "SWGR-D101"), ("DELTA", "ATS-D108")],
)
def test_partial_release_packages_keep_an_open_configuration_note(project: str, tag: str) -> None:
    # Adversarial case 6: the whole package cannot release while the note is open.
    result = track(project, tag)
    assert [n.category for n in result.blocking_open] == ["configuration"]
    assert result.status is RuleStatus.FAIL


def scenarios() -> list[Any]:
    found: list[Any] = []
    for project in DEV_PROJECTS:
        data = json.loads((LABELS / f"{project}.json").read_text())
        found += [
            pytest.param(project, s["package_tag"], id=f"{project}-{s['package_tag']}")
            for s in data["scenarios"]
        ]
    return found


@pytest.mark.parametrize(("project", "tag"), scenarios())
def test_no_dev_package_passes_with_an_open_blocking_note(project: str, tag: str) -> None:
    result = track(project, tag)
    if result.status is RuleStatus.PASS:
        assert not result.blocking_open
        assert not result.blocking_unclear
        assert result.reviewed_revision is not None
