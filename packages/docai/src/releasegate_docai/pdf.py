"""PyMuPDF behind small typed functions.

PyMuPDF ships without complete type information, so its untyped calls stay in this module
and the rest of the package sees plain types.
"""

# pyright: reportUnknownMemberType=false, reportUnknownArgumentType=false, reportUnknownVariableType=false

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pymupdf

RawWord = tuple[float, float, float, float, str, int, int]
"""``(x0, y0, x1, y1, text, block, line)`` in PDF points, origin at the top-left."""

RawRect = tuple[float, float, float, float]
"""``(x0, y0, x1, y1)`` in PDF points, origin at the top-left."""


@dataclass(frozen=True)
class RawPage:
    number: int
    width: float
    height: float
    words: list[RawWord]


@dataclass(frozen=True)
class RawTable:
    """A table drawn with rules: its outline and the rectangle of every cell, row by row.

    A cell is ``None`` where a merged cell spans that grid slot.
    """

    bbox: RawRect
    rows: list[list[RawRect | None]]


def _open(data: bytes) -> pymupdf.Document:
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as error:  # PyMuPDF raises several unrelated types here
        raise ValueError(f"not a readable PDF: {error}") from None
    if document.page_count == 0:
        document.close()
        raise ValueError("not a readable PDF: no pages")
    return document


def text_pages(data: bytes) -> list[RawPage]:
    """The words of every page's text layer, unsorted."""
    pages: list[RawPage] = []
    with _open(data) as document:
        for index in range(document.page_count):
            page = document[index]
            rect = page.rect
            words: list[RawWord] = [
                (
                    float(w[0]),
                    float(w[1]),
                    float(w[2]),
                    float(w[3]),
                    str(w[4]),
                    int(w[5]),
                    int(w[6]),
                )
                for w in page.get_text("words")
                if str(w[4]).strip()
            ]
            pages.append(RawPage(index + 1, float(rect.width), float(rect.height), words))
    return pages


def _rect(value: Sequence[float]) -> RawRect:
    x0, y0, x1, y1 = value
    return (float(x0), float(y0), float(x1), float(y1))


def ruled_tables(data: bytes) -> list[list[RawTable]]:
    """The tables drawn with ruling lines on every page, in page order.

    PyMuPDF's line strategy builds the grid from the vector rules and cell borders only.
    Its layout analyzer (``use_layout``) is switched off: it is a learned model that
    reshapes grids around nearby text, and the grid must come from what is drawn.
    """
    pages: list[list[RawTable]] = []
    with _open(data) as document:
        for index in range(document.page_count):
            found = document[index].find_tables(strategy="lines", use_layout=False)
            tables = [] if found is None else found.tables
            pages.append(
                [
                    RawTable(
                        bbox=_rect(table.bbox),
                        rows=[
                            [None if cell is None else _rect(cell) for cell in row.cells]
                            for row in table.rows
                        ],
                    )
                    for table in tables
                ]
            )
    return pages


def render_png(data: bytes, page_number: int, dpi: int) -> bytes:
    """One page as a PNG image."""
    with _open(data) as document:
        if not 1 <= page_number <= document.page_count:
            raise ValueError(f"page {page_number} is outside 1-{document.page_count}")
        pixmap = document[page_number - 1].get_pixmap(dpi=dpi, alpha=False)
        return bytes(pixmap.tobytes("png"))
