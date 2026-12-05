"""Numbered review notes from a reviewer's comment document (SPEC §4.6).

Reviewers return comments in two common shapes, and both are read by what they print:

* a **comment log**: a table with a number column (``No.``, ``Item``, ``#``) and a
  comment column (``Comment``, ``Remarks``), often with a sheet and a type column;
* a **memorandum**: numbered paragraphs (``1. Sheet E-102: ...``) under a heading that
  names the submittal and revision.

Each note is a separate :class:`~releasegate_core.records.ReviewNote` whose text is
grounded in the page. The submittal number and revision come from the document's header
line (``Submittal 26 23 00-003 Rev A`` or ``Re: ... submittal 26 23 00-018, revision 0``).

**Blocking is not decided here.** The project policy decides it in
:func:`releasegate_rules.notes.classify` from the note's printed category and words. The
extractor marks a note release-blocking only when the document itself prints that it is
(a ``Blocking`` or ``Hold`` column answered yes), and says so in ``classification_basis``.
Every other note is passed on with ``blocking=False`` and a basis that names the policy as
the decider, which the rules read as "not marked", never as "non-blocking".

A comment row without a readable number, or a note number printed twice, is reported as
an :class:`~releasegate_core.records.ExtractionIssue` rather than renumbered or merged.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from releasegate_core.records import ExtractionIssue, Grounded, ReviewNote
from releasegate_docai.extract.labels import Line, Located, normalize_label
from releasegate_docai.extract.po import normalize_revision
from releasegate_docai.extract.reader import FieldReader, Signal, located
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.pages import Page, read_pdf
from releasegate_docai.tables import Table, TableCell, extract_tables, union_bbox

NOT_MARKED_BASIS = (
    "not marked release-blocking in the document; the project policy decides (track_review_notes)"
)
"""``classification_basis`` of a note the document does not mark as blocking."""

NUMBER_HEADINGS = frozenset({"no", "item", "item no", "comment no", "note no", "ref", "number"})
COMMENT_HEADINGS = frozenset(
    {"comment", "comments", "review comment", "review comments", "remarks", "note", "notes"}
)
CATEGORY_HEADINGS = frozenset({"type", "category", "class", "classification", "comment type"})
BLOCKING_HEADINGS = frozenset({"blocking", "release blocking", "hold", "blocks release"})
_YES = frozenset({"yes", "y", "x", "true", "hold"})

_NOTE_NUMBER = re.compile(r"^(?P<number>\d{1,3}[a-z]?)\.?$", re.IGNORECASE)
_NUMBERED_LINE = re.compile(r"^(?P<number>\d{1,3})[.)]\s+(?P<text>\S.*)$")
_SUBMITTAL = re.compile(
    r"(?i)\bsubmittal(?:\s+(?:no\.?|number|#))?\s*[:#]?\s*"
    r"(?P<number>\d{2}\s?\d{2}\s?\d{2}(?:[.-]\d{1,4})+|[A-Z0-9][A-Z0-9./-]*\d[A-Z0-9./-]*)"
)
_REVISION = re.compile(
    r"(?i)\brev(?:ision)?\b\.?\s*(?:no\.?\s*)?[:#]?\s*(?P<revision>[A-Z0-9]{1,3})\b"
)
_SHEET_PREFIX = re.compile(r"(?i)^(?:sheet|drawing|dwg\.?)\s+[A-Z0-9][A-Z0-9./-]*\s*:\s")
_INDENT_SLACK = 2.0
"""Points a continuation line may start left of its item's text and still belong to it."""
_GAP_LINES = 1.6
"""A continuation line starts within this many line heights below the line above it."""


@dataclass(slots=True)
class ReviewNotesExtraction:
    """The notes read from one comment document, with the header it names them under."""

    notes: list[ReviewNote] = field(default_factory=list[ReviewNote])
    submittal_number: Grounded[str] | None = None
    revision: Grounded[str] | None = None
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


@dataclass(frozen=True, slots=True)
class _Draft:
    number: str
    text: str
    where: Located
    category: tuple[str, Located] | None = None
    blocking: tuple[str, str] | None = None
    """``(heading, printed answer)`` when a blocking column marks the note."""


# --- Header --------------------------------------------------------------------------


def _header(
    reader: FieldReader, before: tuple[int, float] | None
) -> tuple[Grounded[str] | None, Grounded[str] | None]:
    """The submittal number and the revision printed on the line that names the
    submittal, above the first note."""
    numbers: list[Signal[str]] = []
    revisions: list[Signal[str]] = []
    for line in reader.text.lines:
        if before is not None and (line.page, line.located.bbox[1]) >= before:
            continue
        match = _SUBMITTAL.search(line.text)
        if match is None:
            continue
        printed = match.group("number").rstrip(",.;:")
        numbers.append(Signal(" ".join(printed.split()), printed, line.located))
        revision = _REVISION.search(line.text, match.end())
        if revision is not None:
            label = revision.group("revision")
            revisions.append(Signal(normalize_revision(label), label, line.located))
    if not revisions:
        for value in reader.text.cell_values(("Revision", "Rev")):
            text = value.text.strip()
            if re.fullmatch(r"[A-Za-z0-9]{1,3}", text):
                revisions.append(Signal(normalize_revision(text), text, value))
    number = reader.agreed("review_notes.submittal_number", numbers)
    revision = reader.agreed("review_notes.revision", revisions)
    return number, revision


# --- Comment logs (tables) -----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Columns:
    header_row: int
    number: int
    comment: int
    category: int | None
    blocking: int | None


def _columns(table: Table) -> _Columns | None:
    """The header row and columns of a comment log, or ``None`` for another table."""
    for row in range(min(table.n_rows, 3)):
        headings: dict[str, int] = {}
        for cell in table.row(row):
            if cell is not None and cell.text:
                text = cell.text.strip()
                headings.setdefault("no" if text == "#" else normalize_label(text), cell.column)
        number = next((c for h, c in headings.items() if h in NUMBER_HEADINGS), None)
        comment = next((c for h, c in headings.items() if h in COMMENT_HEADINGS), None)
        if number is None or comment is None or number == comment:
            continue
        return _Columns(
            header_row=row,
            number=number,
            comment=comment,
            category=next((c for h, c in headings.items() if h in CATEGORY_HEADINGS), None),
            blocking=next((c for h, c in headings.items() if h in BLOCKING_HEADINGS), None),
        )
    return None


def _text(cell: TableCell | None) -> str:
    return " ".join(cell.text.split()) if cell is not None else ""


def _table_drafts(reader: FieldReader, tables: Sequence[Table]) -> tuple[list[_Draft], bool]:
    drafts: list[_Draft] = []
    found = False
    for table in tables:
        columns = _columns(table)
        if columns is None:
            continue
        found = True
        heading = table.cell(columns.header_row, columns.blocking) if columns.blocking else None
        for row in range(columns.header_row + 1, table.n_rows):
            cells = table.row(row)
            number_cell = cells[columns.number]
            comment_cell = cells[columns.comment]
            comment = _text(comment_cell)
            number = _NOTE_NUMBER.match(_text(number_cell))
            if not comment or comment_cell is None:
                continue
            if number is None:
                reader.issue(
                    "review_notes.note_number",
                    "unnumbered",
                    f"a comment on page {table.page} has no readable number",
                )
                continue
            category = None
            if columns.category is not None:
                cell = cells[columns.category]
                if cell is not None and _text(cell):
                    category = (_text(cell), located(table, cell))
            blocking = None
            if columns.blocking is not None and heading is not None:
                answer = _text(cells[columns.blocking])
                if normalize_label(answer) in _YES:
                    blocking = (_text(heading), answer)
            drafts.append(
                _Draft(
                    number=number.group("number").lower(),
                    text=comment,
                    where=located(table, comment_cell),
                    category=category,
                    blocking=blocking,
                )
            )
    return drafts, found


# --- Memoranda (numbered paragraphs) -------------------------------------------------


def _line_height(line: Line) -> float:
    return max(w.bbox[3] - w.bbox[1] for w in line.words)


def _memo_drafts(pages: Sequence[Page]) -> list[_Draft]:
    drafts: list[_Draft] = []
    for page in pages:
        lines = [Line(page.number, tuple(words)) for words in page.lines() if words]
        index = 0
        while index < len(lines):
            line = lines[index]
            match = _NUMBERED_LINE.match(line.text)
            index += 1
            if match is None or len(line.words) < 2:
                continue
            text_left = line.words[1].bbox[0]
            members = [line]
            while index < len(lines):
                after = lines[index]
                if _NUMBERED_LINE.match(after.text):
                    break
                previous = members[-1]
                same_block = after.words[0].block == previous.words[0].block
                gap = after.words[0].bbox[1] - max(w.bbox[3] for w in previous.words)
                aligned = after.words[0].bbox[0] >= text_left - _INDENT_SLACK
                close = gap <= _GAP_LINES * _line_height(previous)
                # A wrapped line stays in its paragraph's block. Without block structure
                # (OCR), a continuation hangs under the item's text, not under its
                # number, so a signature below the last note never joins it.
                if not (same_block or (aligned and close)):
                    break
                members.append(after)
                index += 1
            words = [w for member in members for w in member.words][1:]
            # A leading sheet reference ("Sheet E-102:") is where the note applies, as
            # the sheet column of a comment log is; the note is the words after it.
            prefix = _SHEET_PREFIX.match(" ".join(w.text for w in words))
            if prefix is not None and len(prefix.group(0).split()) < len(words):
                words = words[len(prefix.group(0).split()) :]
            text = " ".join(w.text for w in words)
            drafts.append(
                _Draft(
                    number=match.group("number"),
                    text=text,
                    where=Located(text, page.number, union_bbox([w.bbox for w in words])),
                )
            )
    return drafts


# --- Notes ---------------------------------------------------------------------------


def _first_position(drafts: Sequence[_Draft]) -> tuple[int, float] | None:
    if not drafts:
        return None
    return min((d.where.page, d.where.bbox[1]) for d in drafts)


def extract_review_comments(
    pages: Sequence[Page], *, doc_id: str, sha256: str, tables: Sequence[Table] = ()
) -> ReviewNotesExtraction:
    """Read every numbered note of a comment log or memorandum, each grounded."""
    reader = FieldReader(pages, tables, doc_id, sha256, ("Revision", "Rev"))
    drafts, is_log = _table_drafts(reader, tables)
    if not is_log:
        drafts = _memo_drafts(pages)
    number, revision = _header(reader, _first_position(drafts))
    if not drafts:
        reader.issue("review_notes", "missing", "no numbered comment was found")
    seen: dict[str, str] = {}
    notes: list[ReviewNote] = []
    for draft in drafts:
        name = f"review_notes.{draft.number}"
        if draft.number in seen:
            reader.issue(
                f"{name}.note_number",
                "duplicate_number",
                "the same note number is printed for more than one comment",
            )
        seen[draft.number] = draft.text
        text = reader.keep(draft.text, draft.text, draft.where, f"{name}.text")
        if text is None:
            continue
        category = None
        if draft.category is not None:
            printed, where = draft.category
            kept = reader.keep(printed, printed, where, f"{name}.category")
            category = kept.value if kept is not None else None
        blocking, basis = False, NOT_MARKED_BASIS
        if draft.blocking is not None:
            heading, answer = draft.blocking
            blocking, basis = True, f"printed as release-blocking ({heading}: {answer})"
        notes.append(
            ReviewNote(
                doc_id=doc_id,
                submittal_number=number.value if number is not None else None,
                revision=revision.value if revision is not None else None,
                note_number=draft.number,
                text=text,
                category=category,
                blocking=blocking,
                classification_basis=basis,
            )
        )
    return ReviewNotesExtraction(
        notes=notes,
        submittal_number=number,
        revision=revision,
        issues=reader.issues,
        report=reader.report,
    )


def read_review_comments(
    data: bytes, *, doc_id: str, sha256: str, file_name: str | None = None
) -> ReviewNotesExtraction:
    """Read a reviewer's comment PDF. ``file_name`` is accepted for the reader registry
    and not used: a file name is not evidence."""
    del file_name
    pages = read_pdf(data)
    return extract_review_comments(
        pages, doc_id=doc_id, sha256=sha256, tables=extract_tables(data, pages)
    )


__all__ = [
    "NOT_MARKED_BASIS",
    "ReviewNotesExtraction",
    "extract_review_comments",
    "read_review_comments",
]
