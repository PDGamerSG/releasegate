"""The page model: words with bounding boxes in PDF points, from a text layer or OCR.

Every extractor works on this model, and every citation points into it. Coordinates are
PDF points with the origin at the top-left of the page, the same convention as
:data:`releasegate_core.evidence.BBox`. Words come in reading order with their block and
line numbers, so a value can be cited by the exact words that print it.

Native PDFs are read through PyMuPDF (:func:`read_pdf`). A page with no words has no text
layer and goes to OCR (:mod:`releasegate_docai.ocr`), which produces the same model
with per-word confidence.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.evidence import BBox
from releasegate_core.storage import sha256_hex
from releasegate_docai import ocr, pdf

TextSource = Literal["text_layer", "ocr"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Word(_Model):
    text: Annotated[str, Field(min_length=1)]
    bbox: BBox
    block: Annotated[int, Field(ge=0)]
    line: Annotated[int, Field(ge=0)]
    """Line number within the page, counted across blocks, in reading order."""
    source_line: Annotated[int, Field(ge=0)] | None = None
    """Line within the original PDF block, when available."""
    confidence: Annotated[float, Field(ge=0, le=1)] = 1.0
    """1.0 for a text layer; the recognizer's confidence for OCR."""

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        x0, y0, x1, y1 = self.bbox
        if x1 < x0 or y1 < y0:
            raise ValueError("bbox must be (x0, y0, x1, y1) with x1 >= x0 and y1 >= y0")
        return self


class Page(_Model):
    number: Annotated[int, Field(ge=1)]
    """1-based page number, as citations use it."""
    width: Annotated[float, Field(gt=0)]
    height: Annotated[float, Field(gt=0)]
    words: list[Word]
    source: TextSource = "text_layer"

    @property
    def has_text_layer(self) -> bool:
        return self.source == "text_layer" and bool(self.words)

    def lines(self) -> list[list[Word]]:
        """Words grouped by line, in reading order."""
        grouped: dict[int, list[Word]] = {}
        for word in self.words:
            grouped.setdefault(word.line, []).append(word)
        return [grouped[key] for key in sorted(grouped)]

    def text(self) -> str:
        return "\n".join(" ".join(w.text for w in line) for line in self.lines())


LINE_OVERLAP = 0.5
"""Two words share a line when their vertical extents overlap by this share of the
shorter word's height."""


def _same_line(word: pdf.RawWord, line: list[pdf.RawWord]) -> bool:
    top = min(w[1] for w in line)
    bottom = max(w[3] for w in line)
    overlap = min(bottom, word[3]) - max(top, word[1])
    shorter = min(word[3] - word[1], bottom - top)
    return shorter > 0 and overlap >= LINE_OVERLAP * shorter


TALL_WORD = 3.0
"""A word more than this many times the page's median word height is rotated or
oversized text, such as a diagonal "ON HOLD" watermark. Its box spans many text lines,
so it gets a line of its own instead of joining, and merging, the lines it crosses."""


def _middle(words: list[pdf.RawWord]) -> float:
    return sum((w[1] + w[3]) / 2 for w in words) / len(words)


def _lines(words: list[pdf.RawWord]) -> list[list[pdf.RawWord]]:
    """Words grouped into lines top to bottom, each line left to right."""
    heights = sorted(w[3] - w[1] for w in words)
    median = heights[len(heights) // 2] if heights else 0.0
    tall = [w for w in words if median > 0 and w[3] - w[1] > TALL_WORD * median]
    lines: list[list[pdf.RawWord]] = []
    for word in sorted(
        (w for w in words if w not in tall), key=lambda w: ((w[1] + w[3]) / 2, w[0])
    ):
        if lines and _same_line(word, lines[-1]):
            lines[-1].append(word)
        else:
            lines.append([word])
    lines += [[word] for word in tall]
    lines.sort(key=_middle)
    return [sorted(line, key=lambda w: w[0]) for line in lines]


def _text_layer_page(raw: pdf.RawPage) -> Page:
    words = [
        Word(
            text=text,
            bbox=(x0, y0, max(x0, x1), max(y0, y1)),
            block=block,
            line=number,
            source_line=source_line,
        )
        for number, line in enumerate(_lines(raw.words))
        for x0, y0, x1, y1, text, block, source_line in line
    ]
    return Page(number=raw.number, width=raw.width, height=raw.height, words=words)


def _ocr_page(data: bytes, sha256: str, raw: pdf.RawPage) -> Page | None:
    """The page read by OCR, or ``None`` when OCR is off or reads nothing.

    Tesseract's own lines are kept whole, because they follow the slant of a skewed scan
    where single words would not overlap enough to share a line. Lines side by side (a
    label and its value read as separate blocks) are then joined into rows as on a text
    layer.
    """
    found = ocr.recognize_page(
        sha256, raw.number, ocr.DPI, lambda: pdf.render_png(data, raw.number, ocr.DPI)
    )
    if not found:
        return None
    scale = 72 / ocr.DPI
    segments: dict[int, list[ocr.OcrWord]] = {}
    for word in found:
        segments.setdefault(word.line, []).append(word)
    units: list[pdf.RawWord] = []
    members: dict[int, list[ocr.OcrWord]] = {}
    for number, words in segments.items():
        x0 = min(w.left for w in words) * scale
        y0 = min(w.top for w in words) * scale
        x1 = max(w.left + w.width for w in words) * scale
        y1 = max(w.top + w.height for w in words) * scale
        unit: pdf.RawWord = (x0, y0, x1, y1, " ".join(w.text for w in words), number, number)
        members[id(unit)] = words
        units.append(unit)
    result: list[Word] = []
    for row, line in enumerate(_lines(units)):
        for unit in line:
            for word in members[id(unit)]:
                x0, y0 = word.left * scale, word.top * scale
                x1 = min(raw.width, (word.left + word.width) * scale)
                y1 = min(raw.height, (word.top + word.height) * scale)
                x0, y0 = min(x0, x1), min(y0, y1)
                result.append(
                    Word(
                        text=word.text,
                        bbox=(x0, y0, x1, y1),
                        block=word.block,
                        line=row,
                        source_line=word.line,
                        confidence=word.confidence,
                    )
                )
    return Page(number=raw.number, width=raw.width, height=raw.height, words=result, source="ocr")


def read_pdf(data: bytes, *, ocr_pages: bool = True) -> list[Page]:
    """Every page of a PDF with the words of its text layer. Raises ValueError if unreadable.

    A page with no text layer is read by OCR (:mod:`releasegate_docai.ocr`) when it is
    available and ``ocr_pages`` is true; its words then carry the recognizer's confidence
    and the page's ``source`` is ``"ocr"``. Otherwise the page has no words.
    """
    pages: list[Page] = []
    sha256: str | None = None
    for raw in pdf.text_pages(data):
        page = _text_layer_page(raw)
        if not page.words and ocr_pages and ocr.ocr_available():
            sha256 = sha256 or sha256_hex(data)
            page = _ocr_page(data, sha256, raw) or page
        pages.append(page)
    return pages
