"""Review notes from comment logs and memoranda (RG-037)."""

# pymupdf ships no type information for its drawing calls.
# pyright: reportUnknownMemberType=false, reportUnknownArgumentType=false
# pyright: reportUnknownVariableType=false
from __future__ import annotations

import hashlib
import json
from typing import Any

import pymupdf
import pytest

from releasegate_docai.extract.review_notes import NOT_MARKED_BASIS, read_review_comments
from releasegate_docai.grounding import is_grounded_in
from releasegate_docai.pages import read_pdf

from .conftest import DATA, ROOT, text_pdf

DEV = ("ALPHA", "BETA", "DELTA")


def _comment_documents(project: str) -> list[dict[str, Any]]:
    labels = json.loads((ROOT / "data" / "labels" / f"{project}.json").read_text("utf-8"))
    return [
        document
        for scenario in labels["scenarios"]
        for document in scenario["documents"]
        if document["doc_type"] == "review_comments" and document["copy_kind"] == "native"
    ]


def _read(data: bytes) -> Any:
    return read_review_comments(data, doc_id="doc_x", sha256=hashlib.sha256(data).hexdigest())


def log_pdf(rows: list[list[str]], header: list[str]) -> bytes:
    """A one-page comment log: a header line naming the submittal, then a ruled table."""
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 60), "SUBMITTAL REVIEW COMMENTS", fontsize=12)
    for number, line in enumerate(header):
        page.insert_text((72, 84 + 14 * number), line, fontsize=10)
    widths = [40, 60, 280, 60]
    top = 140.0
    for r, row in enumerate(rows):
        x = 72.0
        for c, text in enumerate(row):
            rect = pymupdf.Rect(x, top + 20 * r, x + widths[c], top + 20 * (r + 1))
            page.draw_rect(rect, color=(0, 0, 0), width=0.5)
            if text:
                page.insert_text((x + 3, top + 20 * r + 14), text, fontsize=9)
            x += widths[c]
    data: bytes = document.tobytes()
    return data


@pytest.mark.parametrize("project", DEV)
def test_native_comment_documents_match_printed_notes(project: str) -> None:
    documents = _comment_documents(project)
    assert documents
    for document in documents:
        data = (DATA / document["path"]).read_bytes()
        result = _read(data)
        facts = document["facts"]
        assert result.issues == [], (document["path"], result.issues)
        assert result.submittal_number is not None
        assert result.submittal_number.value == facts["submittal_number"]
        assert result.revision is not None
        assert result.revision.value == facts["revision"]
        expected = {
            key.split(".")[1]: value
            for key, value in facts.items()
            if key.startswith("note.") and key.endswith(".text")
        }
        assert {n.note_number: n.text.value for n in result.notes} == expected, document["path"]
        pages = read_pdf(data)
        for note in result.notes:
            assert note.submittal_number == facts["submittal_number"]
            assert note.revision == facts["revision"]
            assert note.blocking is False
            assert note.classification_basis == NOT_MARKED_BASIS
            assert is_grounded_in(note.text.evidence, pages), note.text.evidence.quote


def test_comment_log_keeps_the_printed_category() -> None:
    result = _read((DATA / "ALPHA/SWBD-1/262413-001_RevA_comments.pdf").read_bytes())
    assert [(n.note_number, n.category) for n in result.notes] == [
        ("1", "Rating"),
        ("2", "Nameplate"),
    ]


def test_memorandum_prints_no_category_and_none_is_invented() -> None:
    result = _read((DATA / "BETA/SWGR-B1/262300-018_Rev0_comments.pdf").read_bytes())
    assert [n.category for n in result.notes] == [None, None]
    # The signature under the last note is not part of it.
    assert "Pemberton" not in result.notes[-1].text.value


def test_a_printed_blocking_column_marks_the_note_and_says_so() -> None:
    data = log_pdf(
        [
            ["No.", "Type", "Comment", "Blocking"],
            ["1", "Rating", "Show the bus bracing rating.", "Yes"],
            ["2", "Editorial", "Correct the title block.", "No"],
        ],
        ["Submittal SUB-014 Rev 2"],
    )
    result = _read(data)
    assert result.issues == []
    first, second = result.notes
    assert first.blocking is True
    assert first.classification_basis == "printed as release-blocking (Blocking: Yes)"
    assert second.blocking is False
    assert second.classification_basis == NOT_MARKED_BASIS
    assert first.submittal_number == "SUB-014"
    assert first.revision == "2"


def test_unnumbered_and_repeated_comments_are_reported_not_renumbered() -> None:
    data = log_pdf(
        [
            ["No.", "Type", "Comment", ""],
            ["1", "Rating", "Show the bus bracing rating.", ""],
            ["", "Rating", "Show the withstand rating.", ""],
            ["1", "Editorial", "Correct the title block.", ""],
        ],
        ["Submittal SUB-014 Rev 2"],
    )
    result = _read(data)
    assert [n.note_number for n in result.notes] == ["1", "1"]
    reasons = {(issue.field, issue.reason) for issue in result.issues}
    assert ("review_notes.note_number", "unnumbered") in reasons
    assert ("review_notes.1.note_number", "duplicate_number") in reasons


def test_memorandum_wrapped_note_keeps_its_continuation_lines() -> None:
    data = text_pdf(
        [
            "MEMORANDUM",
            "Re: submittal 26 13 00-207, revision B",
            "1. The main bus bracing is not shown for the 65 kA",
            "   short-circuit rating.",
            "2. Correct the title block.",
        ]
    )
    result = _read(data)
    assert result.issues == []
    assert [(n.note_number, n.text.value) for n in result.notes] == [
        ("1", "The main bus bracing is not shown for the 65 kA short-circuit rating."),
        ("2", "Correct the title block."),
    ]
    assert result.notes[0].submittal_number == "26 13 00-207"
    assert result.notes[0].revision == "B"


def test_a_document_without_numbered_comments_gives_no_notes_and_an_issue() -> None:
    result = _read(text_pdf(["MEMORANDUM", "Re: submittal 26 13 00-207", "No comments."]))
    assert result.notes == []
    reasons = [(i.field, i.reason) for i in result.issues]
    assert ("review_notes", "missing") in reasons
    assert ("review_notes.revision", "missing") in reasons
