"""Read native review stamp text, including checkbox and single-disposition layouts."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from releasegate_core.enums import Disposition, ExtractionMethod, Role
from releasegate_core.records import ExtractionIssue, Grounded, Readability, Stamp
from releasegate_docai.extract.labels import Line, Located, normalize_label
from releasegate_docai.extract.po import normalize_revision
from releasegate_docai.extract.reader import FieldReader, Signal, date_field
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.grounding.geometry import block_rows, height
from releasegate_docai.pages import Page, read_pdf

_HEADING = "shop drawing review"
_BOX = re.compile(r"^\[\s*(?P<mark>[xX]?)\s*\]\s*(?P<wording>.+)$")
_REFERENCE = re.compile(
    r"^submittal(?:\s+no\.?)?\s*[:#]?\s*(?P<number>[A-Z0-9][A-Z0-9 .-]*?)"
    r"\s+rev(?:ision)?\s*:?\s*(?P<revision>[A-Z0-9]{1,3})$",
    re.IGNORECASE,
)
_REVIEWER = re.compile(r"^reviewed\s+by:\s*(?P<value>.+)$", re.IGNORECASE)
_ROLE = re.compile(r"^role:\s*(?P<value>.+)$", re.IGNORECASE)
_DATE = re.compile(r"^date\s*:", re.IGNORECASE)
_ROLES = {normalize_label(role.value): role for role in Role}
_ROLES["owner s representative"] = Role.OWNER_REPRESENTATIVE


@dataclass(slots=True)
class StampExtraction:
    """A native review stamp, or a partial record with extraction issues."""

    record: Stamp
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


def has_stamp(pages: Sequence[Page]) -> bool:
    """Whether a page prints a review stamp heading. A document without one carries no
    stamp, so the ingestion pipeline adds no stamp record for it."""
    return any(
        normalize_label(" ".join(page.words[index].text for index in row)) == _HEADING
        for page in pages
        for row in block_rows(page)
    )


def _stamp_lines(pages: Sequence[Page], reader: FieldReader) -> list[Located]:
    lines = [
        Line(page.number, tuple(page.words[index] for index in row)).located
        for page in pages
        for row in block_rows(page)
    ]
    headings = [line for line in lines if normalize_label(line.text) == _HEADING]
    if len(headings) != 1:
        reader.issue("stamp.disposition", "conflicting" if headings else "missing")
        return []
    heading = headings[0]
    scale = height(heading.bbox)
    below = [
        line
        for line in lines
        if line.page == heading.page
        and heading.bbox[1] < line.bbox[1] <= heading.bbox[3] + 20 * scale
    ]
    # The header and the status share a column. Metadata lines align with the reviewer,
    # while a lone disposition can be centered above the reviewer.
    near_heading = [
        line
        for line in below
        if line.bbox[1] <= heading.bbox[3] + 3 * scale
        and line.bbox[0] < heading.bbox[2]
        and line.bbox[2] > heading.bbox[0]
    ]
    anchor = next((line for line in near_heading if line.text.startswith("[")), None)
    if anchor is not None:
        return [line for line in below if abs(line.bbox[0] - anchor.bbox[0]) <= scale]
    dispositions = [line for line in near_heading if Disposition.parse(line.text) is not None]
    reviewer = next(
        (
            line
            for line in below
            if _REVIEWER.fullmatch(line.text)
            and line.bbox[0] < heading.bbox[2]
            and line.bbox[2] > heading.bbox[0]
            and line.bbox[1] <= heading.bbox[3] + 6 * scale
        ),
        None,
    )
    if reviewer is None:
        reader.issue("stamp.disposition", "missing")
        return []
    return dispositions + [
        line
        for line in below
        if abs(line.bbox[0] - reviewer.bbox[0]) <= scale and line not in dispositions
    ]


def _disposition(reader: FieldReader, lines: Sequence[Located]) -> Grounded[Disposition] | None:
    if any(line.text.startswith("[") for line in lines):
        candidates = [
            (match.group("wording"), line)
            for line in lines
            if (match := _BOX.fullmatch(line.text)) is not None and match.group("mark")
        ]
    else:
        candidates = [
            (line.text, line) for line in lines if Disposition.parse(line.text) is not None
        ]
    if len(candidates) != 1:
        reader.issue("stamp.disposition", "conflicting" if candidates else "missing")
        return None
    wording, line = candidates[0]
    disposition = Disposition.parse(wording)
    if disposition is None:
        reader.issue("stamp.disposition", "unrecognized", wording)
        return None
    return reader.keep(disposition, line.text, line, "stamp.disposition")


def _whole_word(text: str, match: re.Match[str], group: str) -> str:
    """The printed word that holds ``group``: ``RevA`` when a scan prints the revision
    against its label. The grounding guard only matches whole words, so the citation
    quotes the word as printed while the value stays ``A``."""
    start = match.start(group)
    while start > 0 and text[start - 1].isalpha():
        start -= 1
    return text[start : match.end(group)]


def _field[T](
    reader: FieldReader,
    lines: Sequence[Located],
    pattern: re.Pattern[str],
    group: str,
    name: str,
    parse: Callable[[str], T | None],
) -> Grounded[T] | None:
    signals: list[Signal[T]] = []
    for line in lines:
        match = pattern.fullmatch(line.text)
        if match is None:
            continue
        printed = match.group(group)
        value = parse(printed)
        if value is None:
            reader.issue(name, "unrecognized", printed)
            return None
        signals.append(Signal(value, _whole_word(line.text, match, group), line))
    return reader.agreed(name, signals)


def extract_stamp(pages: Sequence[Page], *, doc_id: str, sha256: str) -> StampExtraction:
    """Read the selected disposition and the exact reference named by the stamp."""
    reader = FieldReader(pages, (), doc_id, sha256)
    lines = _stamp_lines(pages, reader)
    if not lines:
        return StampExtraction(
            Stamp(doc_id=doc_id, readability=Readability.UNREADABLE), reader.issues, reader.report
        )
    disposition = _disposition(reader, lines)
    number = _field(reader, lines, _REFERENCE, "number", "stamp.submittal_number", str)
    revision = _field(
        reader, lines, _REFERENCE, "revision", "stamp.applies_to_revision", normalize_revision
    )
    reviewer = _field(reader, lines, _REVIEWER, "value", "stamp.reviewer_name", str)
    role = _field(
        reader,
        lines,
        _ROLE,
        "value",
        "stamp.reviewer_role",
        lambda value: _ROLES.get(normalize_label(value)),
    )
    stamp_date = date_field(
        reader, [line for line in lines if _DATE.match(line.text)], "stamp.stamp_date"
    )
    method = (
        ExtractionMethod.OCR
        if any(page.number == lines[0].page and page.source == "ocr" for page in pages)
        else ExtractionMethod.NATIVE_TEXT
    )
    return StampExtraction(
        Stamp(
            doc_id=doc_id,
            submittal_number=number,
            applies_to_revision=revision,
            disposition=disposition,
            reviewer_name=reviewer,
            reviewer_role=role,
            stamp_date=stamp_date,
            method=method,
        ),
        reader.issues,
        reader.report,
    )


def read_stamp(data: bytes, *, doc_id: str, sha256: str) -> StampExtraction:
    """Read a native review stamp from PDF bytes."""
    return extract_stamp(read_pdf(data), doc_id=doc_id, sha256=sha256)


__all__ = ["StampExtraction", "extract_stamp", "has_stamp", "read_stamp"]
