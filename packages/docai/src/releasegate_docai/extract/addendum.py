"""Addenda and specification changes (SPEC §4.9), from PDFs with a text layer.

An addendum prints its number, its issue date, what it applies to and a table of changed
requirements::

    ADDENDUM NO. 2
    Issued August 27, 2026
    Applies to: SWBD-D113 (switchboard)
    Item                   Requirement
    Interrupting rating    65 kAIC

Each value is cited where it is printed. The package types come from the words of the
"Applies to" line ("switchboard", "transformer"); a word that names no known type leaves
the types unstated, never guessed, so R7 decides relevance from the changes. A changed
item is kept under its catalog attribute key when its label names exactly one attribute
of the catalogs that apply; an item whose label names no attribute, or several, is an
issue, and the addendum still counts as a change (R7 then treats relevance as unclear).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from releasegate_core.catalog import AttributeCatalog, available_catalogs, load_catalog
from releasegate_core.enums import PackageType
from releasegate_core.records import Addendum, ExtractionIssue, Grounded
from releasegate_docai.extract.labels import Located
from releasegate_docai.extract.reader import FieldReader, date_field, located
from releasegate_docai.extract.vocab import parse_package_types
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.pages import Page, read_pdf
from releasegate_docai.tables import Table, extract_tables

_NUMBER = re.compile(r"\bADDENDUM\s+(?:NO\.?|NUMBER|#)\s*(?P<number>[0-9]{1,3}[A-Z]?)\b", re.I)
_ISSUED = re.compile(r"^(?:Date\s+)?Issued(?:\s+on)?:?\s+(?P<text>.+)$", re.I)
_APPLIES = re.compile(
    r"^(?:Applies\s+to|Applicable\s+to|Affects|Packages?\s+affected)\s*:\s*(?P<text>.+)$", re.I
)
_PAREN_TYPES = re.compile(r"\((?P<types>[^)]+)\)")
_SUMMARY = re.compile(r"^(?:The|This\s+change|Reason)\b.+", re.I)
_LABEL_HEADERS = frozenset({"item", "attribute", "parameter", "description", "requirement for"})
_VALUE_HEADERS = frozenset({"requirement", "new requirement", "revised requirement", "value"})


@dataclass(slots=True)
class AddendumExtraction:
    """The addendum read from one document (``None`` if it is not one) and its issues."""

    addendum: Addendum | None
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


def _types(reader: FieldReader) -> tuple[list[PackageType], Located | None]:
    for match, line in reader.text.line_matches(_APPLIES):
        text = match.group("text")
        inside = _PAREN_TYPES.search(text)
        words = inside.group("types") if inside else text
        parsed = parse_package_types(words)
        if parsed is None or parsed[1] or not parsed[0]:
            reader.issue(
                "affected_package_types", "unknown_package_type", f"{words!r} names no type"
            )
            return [], None
        return parsed[0], Located(words, line.page, line.located.bbox)
    return [], None


def _change_rows(tables: Sequence[Table]) -> list[tuple[Table, int, int]]:
    """(table, label column, value column) for each table headed like a change list."""
    found: list[tuple[Table, int, int]] = []
    for table in tables:
        if table.header_rows < 1 or table.n_columns < 2:
            continue
        headers = [c.text.strip().lower() if c is not None else "" for c in table.row(0)]
        label = next((i for i, h in enumerate(headers) if h in _LABEL_HEADERS), None)
        value = next((i for i, h in enumerate(headers) if h in _VALUE_HEADERS), None)
        if label is not None and value is not None and label != value:
            found.append((table, label, value))
    return found


def _catalogs(types: list[PackageType]) -> list[AttributeCatalog]:
    chosen = types or available_catalogs()
    return [load_catalog(t) for t in chosen if t in available_catalogs()]


def _changes(
    reader: FieldReader, tables: Sequence[Table], types: list[PackageType]
) -> tuple[dict[str, Grounded[str]], int]:
    catalogs = _catalogs(types)
    changes: dict[str, Grounded[str]] = {}
    rows = 0
    for table, label_col, value_col in _change_rows(tables):
        for row in table.body():
            label, value = row[label_col], row[value_col]
            if label is None or value is None or not label.text or not value.text:
                continue
            rows += 1
            keys = {spec.key for c in catalogs for spec in c.match_label(label.text.strip())}
            if len(keys) != 1:
                why = "names no attribute" if not keys else f"could name {sorted(keys)}"
                reader.issue("changes", "unknown_label", f"{label.text!r} {why}")
                continue
            (key,) = keys
            text = value.text.strip()
            kept = reader.keep(text, text, located(table, value), f"changes.{key}")
            if kept is not None:
                changes[key] = kept
    return changes, rows


def extract_addendum(
    pages: Sequence[Page], *, doc_id: str, sha256: str, tables: Sequence[Table] = ()
) -> AddendumExtraction:
    reader = FieldReader(pages, tables, doc_id, sha256)
    numbers = reader.text.line_matches(_NUMBER)
    if not numbers:
        reader.issue("document", "not_an_addendum", "no addendum number is printed")
        return AddendumExtraction(addendum=None, issues=reader.issues, report=reader.report)
    match, line = numbers[0]
    number = reader.keep(match.group("number"), match.group("number"), line.located, "number")
    if number is None:
        return AddendumExtraction(addendum=None, issues=reader.issues, report=reader.report)
    issued = [
        Located(m.group("text"), ln.page, ln.located.bbox)
        for m, ln in reader.text.line_matches(_ISSUED)
    ]
    issue_date = date_field(reader, issued, "issue_date")
    if issue_date is None and not issued:
        reader.issue("issue_date", "missing", "no issue date is printed")
    types, where = _types(reader)
    affected = (
        reader.keep(where.text, where.text, where, "affected_package_types")
        if where is not None
        else None
    )
    changes, rows = _changes(reader, tables, types if affected is not None else [])
    summary_lines = [ln for _, ln in reader.text.line_matches(_SUMMARY)]
    summary = (
        reader.keep(
            summary_lines[0].text, summary_lines[0].text, summary_lines[0].located, "summary"
        )
        if summary_lines
        else None
    )
    if rows == 0:
        reader.issue("changes", "missing", "no table of changed requirements is printed")
    addendum = Addendum(
        doc_id=doc_id,
        number=number,
        issue_date=issue_date,
        affected_package_types=types if affected is not None else [],
        affected_evidence=affected.evidence if affected is not None else None,
        changes=changes,
        summary=summary,
    )
    return AddendumExtraction(addendum=addendum, issues=reader.issues, report=reader.report)


def read_addendum(data: bytes, *, doc_id: str, sha256: str) -> AddendumExtraction:
    pages = read_pdf(data)
    return extract_addendum(pages, doc_id=doc_id, sha256=sha256, tables=extract_tables(data, pages))


__all__ = ["AddendumExtraction", "extract_addendum", "read_addendum"]
