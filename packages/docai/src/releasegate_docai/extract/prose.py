"""Running text of letters and emails, searchable by pattern, with every kept value cited.

Quotes, delegation letters, contract articles, addenda and release emails state their
facts in sentences ("Delivery: 22-26 weeks (calendar) after receipt of release to
manufacture."), and a sentence often wraps across lines. :class:`Prose` turns a PDF's
pages into paragraphs and an email into its new text and headers, so one pattern finds a
fact in either. :meth:`Prose.keep` sends what a pattern found through the grounding
guard: on a PDF it cites the printed words with their page and box, and in an email it
cites the body or the header by locator and quotes it verbatim.

Only the new text of an email is searched: quoted replies, forwarded headers and
signatures below the ``--`` delimiter never become facts of the message that quotes them.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from releasegate_core.enums import ExtractionMethod
from releasegate_core.evidence import BBox
from releasegate_core.records import ExtractionIssue, Grounded
from releasegate_docai.extract.reader import padded
from releasegate_docai.grounding import GroundingReport, SourcePages, ground, ground_text
from releasegate_docai.mail import MailMessage
from releasegate_docai.pages import Page, Word, read_pdf
from releasegate_docai.tables import union_bbox

PARAGRAPH_GAP = 0.45
"""Two lines of different PDF blocks still belong to one paragraph when the gap between
them is below this share of the line height and the first line runs to the margin."""


@dataclass(frozen=True, slots=True)
class Passage:
    """A paragraph of a PDF page, a span of an email's new text, or one email header."""

    text: str
    page: int | None = None
    lines: tuple[tuple[int, int, BBox], ...] = ()
    """For a PDF paragraph: the character range of each line in ``text`` and its box."""
    locator: str | None = None
    """For email text: ``body`` or ``header:<name>``."""

    def box(self, start: int = 0, end: int | None = None) -> BBox | None:
        """The union box of the lines the character range ``[start, end)`` touches."""
        stop = len(self.text) if end is None else end
        boxes = [box for a, b, box in self.lines if a < stop and b > start]
        return union_bbox(boxes) if boxes else None


@dataclass(frozen=True, slots=True)
class Sentence:
    """One sentence of a passage, by character range."""

    passage: Passage
    start: int
    end: int

    @property
    def text(self) -> str:
        return self.passage.text[self.start : self.end]


@dataclass(frozen=True, slots=True)
class Hit:
    """A pattern match inside one passage."""

    match: re.Match[str]
    passage: Passage

    def group(self, name: str | int = 0) -> str:
        return self.match.group(name) or ""

    def span(self, name: str | int = 0) -> tuple[int, int]:
        return self.match.span(name)


def _line_box(words: Sequence[Word]) -> BBox:
    return union_bbox([w.bbox for w in words])


def _paragraphs(page: Page) -> list[Passage]:
    lines = [words for words in page.lines() if words]
    if not lines:
        return []
    right = max(_line_box(words)[2] for words in lines)
    groups: list[list[list[Word]]] = []
    for words in lines:
        if groups:
            previous = groups[-1][-1]
            shared = {w.block for w in words} & {w.block for w in previous}
            before, box = _line_box(previous), _line_box(words)
            line_height = max(box[3] - box[1], 1.0)
            flows_on = (
                box[1] - before[3] < PARAGRAPH_GAP * line_height
                and abs(box[0] - before[0]) <= 2.0
                and before[2] >= right - 0.15 * (right - before[0])
            )
            if shared or flows_on:
                groups[-1].append(words)
                continue
        groups.append([words])
    passages: list[Passage] = []
    for group in groups:
        text = ""
        spans: list[tuple[int, int, BBox]] = []
        for words in group:
            if text:
                text += " "
            line = " ".join(w.text for w in words)
            spans.append((len(text), len(text) + len(line), _line_box(words)))
            text += line
        passages.append(Passage(text=text, page=page.number, lines=tuple(spans)))
    return passages


@dataclass(slots=True)
class Prose:
    """One document's running text, its grounding source and the issues met reading it."""

    doc_id: str
    sha256: str
    passages: list[Passage]
    pages: Sequence[Page] = ()
    message: MailMessage | None = None
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)

    @classmethod
    def from_pages(cls, pages: Sequence[Page], *, doc_id: str, sha256: str) -> Prose:
        passages = [p for page in pages for p in _paragraphs(page)]
        return cls(doc_id=doc_id, sha256=sha256, passages=passages, pages=pages)

    @classmethod
    def from_mail(cls, message: MailMessage) -> Prose:
        """The new text of ``message``, span by span, then its subject line."""
        body = message.body
        passages = [Passage(text=body.text[a:b], locator="body") for a, b in body.new_spans]
        subject = message.headers.get("subject")
        if subject:
            passages.append(Passage(text=subject, locator="header:subject"))
        return cls(
            doc_id=message.doc_id,
            sha256=message.sha256,
            passages=passages,
            message=message,
            issues=list(message.issues),
        )

    @property
    def body(self) -> list[Passage]:
        """Passages other than headers."""
        return [p for p in self.passages if not (p.locator or "").startswith("header:")]

    def issue(self, name: str, reason: str, detail: str | None = None) -> None:
        self.issues.append(
            ExtractionIssue(doc_id=self.doc_id, field=name, reason=reason, detail=detail)
        )

    def find(
        self, pattern: re.Pattern[str], passages: Sequence[Passage] | None = None
    ) -> list[Hit]:
        """Every match of ``pattern``, passage by passage, in reading order."""
        found: list[Hit] = []
        for passage in self.passages if passages is None else passages:
            found += [Hit(m, passage) for m in pattern.finditer(passage.text)]
        return found

    def sentences(self, passages: Sequence[Passage] | None = None) -> Iterator[Sentence]:
        """Each sentence of each passage, in reading order."""
        for passage in self.passages if passages is None else passages:
            for start, end in sentence_spans(passage.text):
                yield Sentence(passage, start, end)

    def keep[T](
        self,
        value: T,
        printed: str,
        passage: Passage,
        name: str,
        *,
        span: tuple[int, int] | None = None,
        unit: str | None = None,
    ) -> Grounded[T] | None:
        """``value`` cited where ``printed`` appears in ``passage`` (near ``span``), or
        ``None`` with a ``not_grounded`` issue."""
        if passage.locator is not None:
            result = ground_text(
                value,
                printed,
                passage.text,
                doc_id=self.doc_id,
                sha256=self.sha256,
                locator=passage.locator,
                name=name,
                unit=unit,
                report=self.report,
            )
        else:
            start, end = span if span is not None else (0, len(passage.text))
            box = passage.box(start, end) or passage.box()
            result = ground(
                value,
                printed,
                SourcePages(self.doc_id, self.sha256, self.pages),
                name,
                unit=unit,
                page=passage.page,
                region=padded(box) if box is not None else None,
                report=self.report,
            )
        if isinstance(result, ExtractionIssue):
            self.issues.append(result)
            return None
        return result

    def keep_hit[T](
        self, value: T, hit: Hit, name: str, group: str | int = 0, *, unit: str | None = None
    ) -> Grounded[T] | None:
        """``value`` cited by the text of ``group`` in a pattern match."""
        return self.keep(
            value, hit.group(group), hit.passage, name, span=hit.span(group), unit=unit
        )

    def header(self, header: str, printed: str, name: str) -> Grounded[str] | None:
        """``printed`` cited in an email header (``from``, ``to``, ``subject``)."""
        text = self.message.headers.get(header) if self.message is not None else None
        if not text:
            self.issue(name, "missing", f"the message has no {header} header")
            return None
        return self.keep(printed, printed, Passage(text=text, locator=f"header:{header}"), name)

    def sent(self, name: str) -> Grounded[datetime] | None:
        """The send time of the email, cited by its ``Date`` header."""
        if self.message is None or self.message.sent is None:
            self.issue(name, "missing", "the message has no readable send time")
            return None
        text = self.message.headers.get("date", "")
        result = ground_text(
            self.message.sent,
            text,
            text,
            doc_id=self.doc_id,
            sha256=self.sha256,
            locator="header:date",
            name=name,
            method=ExtractionMethod.EMAIL,
            report=self.report,
        )
        if isinstance(result, ExtractionIssue):
            self.issues.append(result)
            return None
        return result


def pdf_pages(data: bytes, *, doc_id: str, file_name: str | None) -> list[Page] | ExtractionIssue:
    """The pages of a PDF with a text layer, or the issue that stops reading it."""
    name = file_name or "the file"
    try:
        pages = read_pdf(data)
    except ValueError as error:
        return ExtractionIssue(
            doc_id=doc_id, field="document", reason="unreadable", detail=f"{name}: {error}"
        )
    if not any(page.words for page in pages):
        return ExtractionIssue(
            doc_id=doc_id,
            field="document",
            reason="no_text_layer",
            detail=f"{name} has no text layer and OCR read nothing",
        )
    return pages


_ABBREVIATIONS = frozenset(
    {"no", "nos", "ref", "inc", "ltd", "co", "corp", "approx", "e.g", "i.e", "vs", "mr", "ms"}
    | {"mrs", "dr", "st", "fig", "art", "sec", "para", "jan", "feb", "mar", "apr", "jun", "jul"}
    | {"aug", "sep", "sept", "oct", "nov", "dec"}
)
_STOP = re.compile(r"(?P<word>[\w.]*)(?P<close>[)\]\"'\u2019\u201d]*)\.(?=\s|$)")


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Character ranges of the sentences of ``text``: each ends at a full stop followed by
    a space, except after an abbreviation (``No.``, ``approx.``) or an initial. A stop
    after a closing bracket or quote (``(UPS-G1).``) always ends a sentence."""
    spans: list[tuple[int, int]] = []
    start = 0
    for match in _STOP.finditer(text):
        word = match.group("word")
        closed = bool(match.group("close"))
        if not closed and (
            not word or len(word) == 1 or "." in word or word.lower() in _ABBREVIATIONS
        ):
            continue
        spans.append((start, match.end()))
        start = match.end()
    spans.append((start, len(text)))
    return [
        (a + len(text[a:b]) - len(text[a:b].lstrip()), b) for a, b in spans if text[a:b].strip()
    ]


__all__ = ["Hit", "Passage", "Prose", "Sentence", "pdf_pages", "sentence_spans"]
