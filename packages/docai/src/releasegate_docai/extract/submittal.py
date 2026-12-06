"""Extraction of submittal headers, sheet indexes and technical attributes.

The renderer has two deliberately different native layouts, and the extractor follows
the printed labels and table roles in both.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from releasegate_core.catalog import AttributeCatalog, load_catalog
from releasegate_core.enums import PackageType
from releasegate_core.records import (
    ExtractionIssue,
    Grounded,
    SubmittalRevision,
)
from releasegate_docai.extract.attributes import choose_catalog, read_attributes
from releasegate_docai.extract.fallback import (
    ExtractionFallback,
    explicit_date,
    identifier,
    missing_fields,
)
from releasegate_docai.extract.labels import Located
from releasegate_docai.extract.po import normalize_revision, written_revision
from releasegate_docai.extract.reader import FieldReader, Signal, date_field, line_signals
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.grounding.geometry import rows
from releasegate_docai.pages import Page, read_pdf
from releasegate_docai.table_headers import ColumnRole, TableKind
from releasegate_docai.tables import Table, extract_tables

SUBMITTAL_NUMBER_LABELS = ("Submittal No.", "Submittal", "Submittal number")
REVISION_LABELS = ("Revision", "Rev")
DATE_LABELS = ("Date", "Issued", "Issue date", "Date issued")
EQUIPMENT_LABELS = ("Equipment", "Equipment tag", "Package")
PO_LABELS = ("Purchase order", "Reference PO", "PO number", "PO")
SPEC_LABELS = ("Specification section", "Spec section", "Specification")

_INLINE_SUBMITTAL = re.compile(
    r"(?i)\b(?:submittal\s+no\.?|submittal)\s*[:#]?\s*"
    r"(?P<number>\d{2}\s+\d{2}\s+\d{2}-\d{3})\b"
)
_INLINE_REVISION = re.compile(
    r"(?i)\b(?:revision|rev)(?=\s*[:#]?\s)\s*[:#]?\s*"
    r"(?P<revision>(?-i:[A-Z]{1,2}\d{0,2}|\d{1,3}))\b"
)
"""A revision is capital letters or digits (``A``, ``B1``, ``03``): a lowercase word after
"Revision" is a heading ("Revision log") or OCR noise, not a revision."""
_INLINE_EQUIPMENT = re.compile(r"(?i)\b(?:equipment|package)\s*:\s*(?P<value>.+)")
_INLINE_PO = re.compile(
    r"(?i)\b(?:purchase\s+order|reference\s+po|po)\b\s*[:#|]?\s*(?P<value>[A-Z0-9-]+)"
)
_INLINE_SPEC = re.compile(r"(?i)\b(?:specification|spec)\s+section\s*:\s*(?P<value>[0-9 -]+)")
_DATA_SHEET = re.compile(r"(?i)\bdata\s+sheet\s+(?P<number>[A-Z]{1,3}-?\d{1,4}[A-Z]?)\s*:")
_EQUIPMENT = re.compile(r"^(?P<tag>[A-Z0-9][A-Z0-9-]*)\s*(?:-|:)\s*(?P<title>.+)$")
_PO = re.compile(r"^[A-Z0-9][A-Z0-9/-]*\d[A-Z0-9/-]*$")
_SUBMITTAL_NUMBER = re.compile(r"^[0-9A-Z][0-9A-Z .-]*\d[0-9A-Z .-]*$")


def inline_po(text: str) -> str | None:
    """The purchase order a line names inline (``Reference PO | EPO-2319``), if any. The
    label must be a whole word and the number must hold a digit, so ``Critical Power``
    names no order."""
    for match in _INLINE_PO.finditer(text):
        if _PO.match(match.group("value")):
            return match.group("value")
    return None


@dataclass(slots=True)
class SubmittalExtraction:
    """A submittal record and the PO reference printed in its header."""

    record: SubmittalRevision | None
    po_number: Grounded[str] | None = None
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)
    package_type: PackageType | None = None


def _equipment(reader: FieldReader) -> tuple[Grounded[str] | None, Grounded[str] | None]:
    values = reader.text.cell_values(EQUIPMENT_LABELS)
    values += [
        Located(match.group("value"), line.page, line.located.bbox)
        for match, line in reader.text.line_matches(_INLINE_EQUIPMENT)
    ]
    if not values:
        reader.issue("package_tag", "missing")
        return None, None
    value = values[0]
    page = next(page for page in reader.text.pages if page.number == value.page)
    x0, y0, x1, y1 = value.bbox
    members = [
        index
        for index, word in enumerate(page.words)
        if x0 <= word.bbox[0] and word.bbox[2] <= x1 and y0 <= word.bbox[1] and word.bbox[3] <= y1
    ]
    printed = " ".join(page.words[index].text for row in rows(page, members) for index in row)
    # Inline matches include their labels in the box, while table cells hold only the value.
    inline = _INLINE_EQUIPMENT.match(printed)
    match = _EQUIPMENT.fullmatch(inline.group("value") if inline else printed)
    if match is None:
        reader.issue("package_tag", "ambiguous", value.text)
        return None, None
    tag = reader.keep(match.group("tag"), match.group("tag"), value, "package_tag")
    title = reader.keep(match.group("title"), match.group("title"), value, "title")
    return tag, title


def _sheets(reader: FieldReader) -> list[str]:
    sheets: list[str] = []
    for table in reader.text.tables:
        if table.kind is not TableKind.SHEET_INDEX:
            continue
        column = table.column_of(ColumnRole.SHEET)
        if column is None:
            continue
        for row in table.body():
            cell = row[column]
            if cell is not None and cell.text:
                sheets.append(cell.text.strip())
    for match, _line in reader.text.line_matches(_DATA_SHEET):
        sheets.append(match.group("number"))
    return list(dict.fromkeys(sheets))


def extract_submittal(
    pages: Sequence[Page],
    *,
    doc_id: str,
    sha256: str,
    tables: Sequence[Table] = (),
    package_type: PackageType | None = None,
    fallback: ExtractionFallback | None = None,
) -> SubmittalExtraction:
    """Read a native or OCR submittal PDF into a grounded record."""
    reader = FieldReader(
        pages,
        tables,
        doc_id,
        sha256,
        (*SUBMITTAL_NUMBER_LABELS, *REVISION_LABELS, *DATE_LABELS, *EQUIPMENT_LABELS, *PO_LABELS),
    )
    number_signals: list[Signal[str]] = []
    for value in reader.text.cell_values(SUBMITTAL_NUMBER_LABELS):
        if _SUBMITTAL_NUMBER.match(value.text.strip()):
            number_signals.append(Signal(value.text.strip(), value.text.strip(), value))
    if not number_signals:
        for match, line in reader.text.line_matches(_INLINE_SUBMITTAL):
            number_signals.append(
                Signal(match.group("number").strip(), match.group("number"), line.located)
            )
    number = reader.agreed("submittal_number", number_signals)

    revision_signals: list[Signal[str]] = []
    for value in reader.text.cell_values(REVISION_LABELS):
        if re.fullmatch(r"\d{1,3}|[A-Za-z]", value.text.strip()):
            revision_signals.append(
                Signal(normalize_revision(value.text.strip()), value.text.strip(), value)
            )
    if not revision_signals:
        revision_signals += line_signals(reader, _INLINE_REVISION, "revision", normalize_revision)
    revision = reader.agreed("revision", revision_signals)
    if fallback is not None and (number is None or revision is None):
        values = fallback.read(
            reader.source,
            reader.issues,
            reader.report,
            "submittal cover",
            missing_fields(
                {
                    "submittal_number": "Submittal number on the cover; copy only the identifier",
                    "revision": "Current revision on the cover; copy only the letter or number",
                },
                {"submittal_number": number, "revision": revision},
                reader.issues,
            ),
        )
        number = number or values.get("submittal_number", identifier)
        revision = revision or values.get("revision", written_revision)
    if number is None or revision is None:
        return SubmittalExtraction(
            record=None, issues=reader.issues, report=reader.report, package_type=package_type
        )

    revision_date = date_field(reader, reader.text.cell_values(DATE_LABELS), "revision_date")
    package_tag, title = _equipment(reader)
    if fallback is not None:
        values = fallback.read(
            reader.source,
            reader.issues,
            reader.report,
            "submittal cover",
            missing_fields(
                {
                    "revision_date": "Issue date of the current cover revision; copy only the date",
                    "package_tag": "Equipment package tag on the cover; copy only the tag",
                },
                {"revision_date": revision_date, "package_tag": package_tag},
                reader.issues,
            ),
            known={"submittal_number": number.value, "revision": revision.value},
        )
        revision_date = revision_date or values.get("revision_date", explicit_date)
        package_tag = package_tag or values.get("package_tag", identifier)
    po_values = [
        value for value in reader.text.cell_values(PO_LABELS) if _PO.match(value.text.strip())
    ]
    if not po_values:
        po_values += [
            Located(match.group("value"), line.page, line.located.bbox)
            for match, line in reader.text.line_matches(_INLINE_PO)
            if _PO.match(match.group("value"))
        ]
    po_number = (
        reader.keep(po_values[0].text.strip(), po_values[0].text.strip(), po_values[0], "po_number")
        if po_values
        else None
    )
    if po_number is None:
        reader.issue("po_number", "missing")

    spec_values = reader.text.cell_values(SPEC_LABELS)
    spec_values += [
        Located(match.group("value").strip(), line.page, line.located.bbox)
        for match, line in reader.text.line_matches(_INLINE_SPEC)
    ]
    spec_section = (
        reader.keep(
            spec_values[0].text.strip(), spec_values[0].text.strip(), spec_values[0], "spec_section"
        )
        if spec_values
        else None
    )

    context = " ".join(line.text for line in reader.text.lines)
    catalog: AttributeCatalog | None = (
        choose_catalog(tables, context) if package_type is None else load_catalog(package_type)
    )
    if catalog is None:
        reader.issue("attributes", "no_catalog", "no attribute catalog matches the document")
        attributes: dict[str, Grounded[str]] = {}
    else:
        attributes = read_attributes(reader, catalog)

    record = SubmittalRevision(
        doc_id=doc_id,
        submittal_number=number,
        revision=revision,
        revision_date=revision_date,
        title=title,
        spec_section=spec_section,
        package_tag=package_tag,
        sheets=_sheets(reader),
        attributes=attributes,
    )
    return SubmittalExtraction(
        record=record,
        po_number=po_number,
        issues=reader.issues,
        report=reader.report,
        package_type=catalog.package_type if catalog is not None else None,
    )


def read_submittal(
    data: bytes,
    *,
    doc_id: str,
    sha256: str,
    package_type: PackageType | None = None,
    fallback: ExtractionFallback | None = None,
) -> SubmittalExtraction:
    pages = read_pdf(data)
    return extract_submittal(
        pages,
        doc_id=doc_id,
        sha256=sha256,
        tables=extract_tables(data, pages),
        package_type=package_type,
        fallback=fallback,
    )


__all__ = ["SubmittalExtraction", "extract_submittal", "read_submittal"]
