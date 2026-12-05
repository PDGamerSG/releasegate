"""The field reader every extractor shares: find, ground, and keep or report.

An extractor collects *signals*: a value it believes a document prints, with the text as
printed and where. :meth:`FieldReader.agreed` keeps a value only when every signal for a
field agrees, and :meth:`FieldReader.keep` sends it through the grounding guard. Anything
dropped becomes an :class:`ExtractionIssue`, so the decision engine sees what is missing
and why.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from releasegate_core.evidence import BBox
from releasegate_core.records import ExtractionIssue, Grounded
from releasegate_docai.dates import find_dates
from releasegate_docai.extract.labels import DocumentText, Located
from releasegate_docai.grounding import GroundingReport, SourcePages, ground
from releasegate_docai.grounding.match import find_spans
from releasegate_docai.pages import Page
from releasegate_docai.tables import Table, TableCell


@dataclass(frozen=True, slots=True)
class Signal[T]:
    """A value a document seems to print, the text as printed, and where."""

    value: T
    printed: str
    where: Located


OCR_NOISE_FLOOR = 0.5
"""An OCR reading below this confidence is noise when a clearer reading of the same field
exists. Readings above it but below the policy's ``min_ocr_confidence`` are kept, and the
rules refuse to decide on them."""


class FieldReader:
    """One document's text, its grounding source and the issues met reading it."""

    def __init__(
        self,
        pages: Sequence[Page],
        tables: Sequence[Table],
        doc_id: str,
        sha256: str,
        known_labels: Iterable[str] = (),
    ) -> None:
        self.text = DocumentText(pages, tables, known_labels)
        self.source = SourcePages(doc_id, sha256, pages)
        self.doc_id = doc_id
        self.issues: list[ExtractionIssue] = []
        self.report = GroundingReport()

    def issue(self, name: str, reason: str, detail: str | None = None) -> None:
        self.issues.append(
            ExtractionIssue(doc_id=self.doc_id, field=name, reason=reason, detail=detail)
        )

    def keep[T](
        self, value: T, printed: str, where: Located, name: str, *, unit: str | None = None
    ) -> Grounded[T] | None:
        result = ground(
            value,
            printed,
            self.source,
            name,
            unit=unit,
            page=where.page,
            region=padded(where.bbox),
            report=self.report,
        )
        if isinstance(result, ExtractionIssue):
            self.issues.append(result)
            return None
        return result

    def printed_confidence(self, where: Located, printed: str) -> float:
        """The recognizer's confidence in ``printed`` where it is printed: 1.0 on a text
        layer, the lowest word confidence of the best OCR reading otherwise."""
        spans = find_spans(printed, self.source.pages, page=where.page, region=padded(where.bbox))
        return max((span.confidence for span in spans), default=1.0)

    def legible[T](self, signals: list[Signal[T]]) -> list[Signal[T]]:
        """``signals`` without OCR noise: readings below :data:`OCR_NOISE_FLOOR`, such as a
        table rule read as ``ae``, are set aside when a clearer reading remains. When every
        reading is that unclear they all stay, so the field is still reported."""
        clear = [
            s for s in signals if self.printed_confidence(s.where, s.printed) >= OCR_NOISE_FLOOR
        ]
        return clear or signals

    def agreed[T](self, name: str, signals: list[Signal[T]]) -> Grounded[T] | None:
        """The value every signal prints, grounded at the first; ``None`` with an issue
        when the signals disagree or there are none."""
        if not signals:
            self.issue(name, "missing")
            return None
        signals = self.legible(signals)
        values = {s.value for s in signals}
        if len(values) > 1:
            printed = ", ".join(sorted({s.printed for s in signals}))
            self.issue(name, "conflicting", f"printed as {printed}")
            return None
        first = signals[0]
        return self.keep(first.value, first.printed, first.where, name)


def date_field(reader: FieldReader, values: Sequence[Located], name: str) -> Grounded[date] | None:
    signals = [
        Signal(value, printed, where)
        for where in values
        for printed, value in find_dates(where.text)
        if isinstance(value, date)
    ]
    return reader.agreed(name, signals)


def line_signals(
    reader: FieldReader,
    pattern: re.Pattern[str],
    group: str,
    normalize: Callable[[str], str] = str,
) -> list[Signal[str]]:
    return [
        Signal(normalize(match.group(group)), match.group(group), line.located)
        for match, line in reader.text.line_matches(pattern)
    ]


def inside_any(where: Located, regions: list[tuple[int, BBox]]) -> bool:
    x = (where.bbox[0] + where.bbox[2]) / 2
    y = (where.bbox[1] + where.bbox[3]) / 2
    return any(
        page == where.page and box[0] <= x <= box[2] and box[1] <= y <= box[3]
        for page, box in regions
    )


def padded(box: BBox) -> BBox:
    """A box one point larger on every side, so the guard finds words on its edge."""
    return (box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1)


def located(table: Table, cell: TableCell) -> Located:
    return Located(cell.text, table.page, cell.text_bbox or cell.bbox)


__all__ = ["FieldReader", "Signal", "inside_any", "located", "padded"]
