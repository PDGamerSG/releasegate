"""Find where a proposed value is printed: exact token spans and unit-aware equivalents.

A value is found when its tokens (:mod:`releasegate_docai.grounding.tokens`) appear as a
contiguous run in one of the page's reading orders, starting and ending at segment edges.
A quantity is also found when a printed quantity is equal after unit conversion, so a
proposed ``65 kA`` is grounded by a printed ``65,000 A``. Digits are never matched
approximately: ``3200`` never grounds ``3300``.

The match reports the exact printed text of the matched words (the quote a citation
shows), the union of their boxes, and the lowest word confidence.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from releasegate_core.evidence import BBox
from releasegate_core.units import Quantity, UnitError, parse_quantity
from releasegate_docai.grounding.geometry import reading_orders
from releasegate_docai.grounding.tokens import Token, comparable, tokenize
from releasegate_docai.pages import Page

MAX_QUANTITY_TOKENS = 4
"""A printed quantity is a number and at most this many following tokens (``65 kA``,
``3,200 A``, ``13.8 kV``)."""


@dataclass(frozen=True, slots=True)
class SpanMatch:
    """One place a value is printed."""

    page: int
    words: tuple[int, ...]
    """Indices into ``Page.words``, in reading order."""
    quote: str
    """The printed text of the matched tokens, verbatim from the page."""
    bbox: BBox
    """Union of the matched words' boxes. A span that wraps covers every line it is on."""
    confidence: float
    """Lowest confidence of the matched words: 1.0 on a text layer."""


@dataclass(frozen=True, slots=True)
class _Placed:
    token: Token
    word: int


def _stream(page: Page, order: Sequence[int]) -> list[_Placed]:
    placed: list[_Placed] = []
    for index in order:
        placed.extend(_Placed(token, index) for token in tokenize(page.words[index].text))
    return placed


def _union(boxes: Sequence[BBox]) -> BBox:
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def _build(page: Page, span: Sequence[_Placed]) -> SpanMatch:
    words: list[int] = []
    for item in span:
        if not words or words[-1] != item.word:
            words.append(item.word)
    pieces: list[str] = []
    for index in words:
        text = page.words[index].text
        own = [item.token for item in span if item.word == index]
        start = own[0].start if index == words[0] else 0
        end = own[-1].end if index == words[-1] else len(text)
        pieces.append(text[start:end])
    boxes = [page.words[index].bbox for index in words]
    confidence = min(page.words[index].confidence for index in words)
    return SpanMatch(
        page=page.number,
        words=tuple(words),
        quote=" ".join(pieces),
        bbox=_union(boxes),
        confidence=confidence,
    )


def _exact(stream: Sequence[_Placed], wanted: tuple[str, ...]) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    size = len(wanted)
    for start in range(len(stream) - size + 1):
        first, last = stream[start].token, stream[start + size - 1].token
        if not (first.segment_start and last.segment_end):
            continue
        if all(stream[start + k].token.text == wanted[k] for k in range(size)):
            spans.append((start, start + size))
    return spans


def _quantity(text: str) -> Quantity | None:
    try:
        return parse_quantity(text)
    except (UnitError, ValueError, ArithmeticError):
        return None


def _equivalent(stream: Sequence[_Placed], page: Page, wanted: Quantity) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for start, item in enumerate(stream):
        if item.token.kind != "number" or not item.token.segment_start:
            continue
        for size in range(2, MAX_QUANTITY_TOKENS + 1):
            end = start + size
            if end > len(stream) or not stream[end - 1].token.segment_end:
                continue
            printed = _build(page, stream[start:end]).quote
            found = _quantity(printed)
            if found is not None and found.unit == wanted.unit and found.value == wanted.value:
                spans.append((start, end))
                break
    return spans


def _inside(box: BBox, region: BBox) -> bool:
    return (
        box[0] >= region[0] and box[1] >= region[1] and box[2] <= region[2] and box[3] <= region[3]
    )


def find_spans(
    value: str,
    pages: Sequence[Page],
    *,
    page: int | None = None,
    region: BBox | None = None,
) -> list[SpanMatch]:
    """Every place ``value`` is printed, in page and reading order, without repeats.

    ``page`` restricts the search to one page and ``region`` to words inside a box on it.
    """
    wanted = comparable(value)
    if not wanted:
        return []
    quantity = _quantity(value)
    matches: list[SpanMatch] = []
    seen: set[tuple[int, tuple[int, ...]]] = set()
    for current in pages:
        if page is not None and current.number != page:
            continue
        for order in reading_orders(current):
            members = order
            if region is not None:
                members = [i for i in order if _inside(current.words[i].bbox, region)]
            stream = _stream(current, members)
            spans = _exact(stream, wanted)
            if quantity is not None:
                spans += _equivalent(stream, current, quantity)
            for start, end in sorted(spans):
                match = _build(current, stream[start:end])
                key = (match.page, match.words)
                if key not in seen:
                    seen.add(key)
                    matches.append(match)
    return matches


def find_in_text(value: str, text: str) -> list[tuple[int, int]]:
    """Character ranges of ``text`` where ``value`` is printed, for plain-text sources
    such as an email body. The same token rules apply; units are matched exactly."""
    wanted = comparable(value)
    if not wanted:
        return []
    tokens = tokenize(text)
    size = len(wanted)
    found: list[tuple[int, int]] = []
    for start in range(len(tokens) - size + 1):
        first, last = tokens[start], tokens[start + size - 1]
        if not (first.segment_start and last.segment_end):
            continue
        if all(tokens[start + k].text == wanted[k] for k in range(size)):
            found.append((first.start, last.end))
    return found
