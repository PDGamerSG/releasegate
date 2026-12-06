"""The grounding guard: keep a value only when the document prints it (AGENTS.md, rule 4).

Every extractor proposes values as *what is printed* (``printed``) and *what it means*
(``value``): ``printed="4000AF"`` with ``value=Decimal(4000)``. The guard looks for the
printed text in the source. Found, it returns a :class:`Grounded` value whose evidence
quotes the words exactly as the page prints them. Not found, it returns an
:class:`ExtractionIssue` with reason ``not_grounded``, and the value is dropped: the rule
that needed it becomes ``unresolved``. Values a model invented are dropped this way.

When the printed text appears several times, ``near`` names a label (``"Revision"``) and
the guard cites the occurrence closest after that label; otherwise the first occurrence in
reading order is cited.

A :class:`GroundingReport` counts proposed, kept and dropped values per field, for the
confidence model (RG-053) and run metrics.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from releasegate_core.enums import ExtractionMethod
from releasegate_core.evidence import BBox, Evidence
from releasegate_core.records import ExtractionIssue, Grounded
from releasegate_docai.grounding.match import SpanMatch, find_in_text, find_spans
from releasegate_docai.pages import Page

NOT_GROUNDED = "not_grounded"
ROW_TOLERANCE = 4.0
"""Points of vertical slack when deciding that a value sits on its label's row."""


@dataclass(frozen=True, slots=True)
class SourcePages:
    """A document's pages with its identity, as the guard needs them."""

    doc_id: str
    sha256: str
    pages: Sequence[Page]


@dataclass(slots=True)
class GroundingReport:
    """Counts of proposed, kept and dropped values, per field."""

    proposed: Counter[str] = field(default_factory=Counter[str])
    kept: Counter[str] = field(default_factory=Counter[str])
    dropped: Counter[str] = field(default_factory=Counter[str])

    def record(self, name: str, *, kept: bool) -> None:
        self.proposed[name] += 1
        (self.kept if kept else self.dropped)[name] += 1

    @property
    def total_proposed(self) -> int:
        return sum(self.proposed.values())

    @property
    def total_dropped(self) -> int:
        return sum(self.dropped.values())

    @property
    def kept_rate(self) -> float:
        """Share of proposed values that were grounded; 1.0 when nothing was proposed."""
        total = self.total_proposed
        return 1.0 if total == 0 else sum(self.kept.values()) / total

    def merge(self, other: GroundingReport) -> None:
        self.proposed.update(other.proposed)
        self.kept.update(other.kept)
        self.dropped.update(other.dropped)


def _distance(label: BBox, value: BBox) -> float:
    """How far ``value`` is from following ``label``: same row to the right first, then
    the rows below. Values above or to the left of the label are never preferred."""
    same_row = abs((label[1] + label[3]) / 2 - (value[1] + value[3]) / 2) <= ROW_TOLERANCE
    if same_row and value[0] >= label[0]:
        return value[0] - label[2]
    if value[1] >= label[1]:
        return 1_000 + (value[1] - label[3]) + abs(value[0] - label[0]) / 10
    return float("inf")


def _choose(
    matches: list[SpanMatch], source: SourcePages, near: str | None, page: int | None
) -> SpanMatch:
    if near is None or len(matches) == 1:
        return matches[0]
    labels = find_spans(near, source.pages, page=page)
    best: tuple[float, int] | None = None
    for position, match in enumerate(matches):
        for label in labels:
            if label.page != match.page:
                continue
            score = _distance(label.bbox, match.bbox)
            if best is None or score < best[0]:
                best = (score, position)
    if best is None or best[0] == float("inf"):
        return matches[0]
    return matches[best[1]]


def _method(source: SourcePages, page_number: int) -> ExtractionMethod:
    for page in source.pages:
        if page.number == page_number:
            return ExtractionMethod.OCR if page.source == "ocr" else ExtractionMethod.NATIVE_TEXT
    return ExtractionMethod.NATIVE_TEXT


def _dropped(doc_id: str, name: str, printed: str, page: int | None) -> ExtractionIssue:
    return ExtractionIssue(
        doc_id=doc_id,
        field=name,
        reason=NOT_GROUNDED,
        detail=f"{printed!r} is not printed in the document",
        page=page,
    )


def ground[T](
    value: T,
    printed: str,
    source: SourcePages,
    name: str,
    *,
    unit: str | None = None,
    near: str | None = None,
    page: int | None = None,
    region: BBox | None = None,
    report: GroundingReport | None = None,
) -> Grounded[T] | ExtractionIssue:
    """``value`` with the citation of ``printed``, or the issue that drops it."""
    matches = find_spans(printed, source.pages, page=page, region=region) if printed.strip() else []
    if report is not None:
        report.record(name, kept=bool(matches))
    if not matches:
        return _dropped(source.doc_id, name, printed, page)
    match = _choose(matches, source, near, page)
    evidence = Evidence(
        doc_id=source.doc_id,
        sha256=source.sha256,
        page=match.page,
        bbox=match.bbox,
        quote=match.quote,
        method=_method(source, match.page),
    )
    return Grounded[T](value=value, evidence=evidence, unit=unit, confidence=match.confidence)


def ground_text[T](
    value: T,
    printed: str,
    text: str,
    *,
    doc_id: str,
    sha256: str,
    locator: str,
    name: str,
    method: ExtractionMethod = ExtractionMethod.EMAIL,
    unit: str | None = None,
    report: GroundingReport | None = None,
) -> Grounded[T] | ExtractionIssue:
    """The same guard for a plain-text source such as the new text of an email.

    The citation uses ``locator`` (for example ``body``) and quotes the source text
    exactly between the first and last matched characters.
    """
    spans = find_in_text(printed, text) if printed.strip() else []
    if report is not None:
        report.record(name, kept=bool(spans))
    if not spans:
        return _dropped(doc_id, name, printed, None)
    start, end = spans[0]
    evidence = Evidence(
        doc_id=doc_id,
        sha256=sha256,
        locator=locator,
        quote=text[start:end],
        method=method,
    )
    return Grounded[T](value=value, evidence=evidence, unit=unit)


def is_grounded_in(evidence: Evidence, pages: Sequence[Page]) -> bool:
    """Whether an existing citation's quote is printed on its page: the citation-accuracy
    check the evaluation runs on every envelope."""
    if evidence.page is None:
        return False
    return bool(find_spans(evidence.quote, pages, page=evidence.page, region=evidence.bbox))
