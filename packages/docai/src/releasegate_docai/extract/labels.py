"""Labelled values on a page: the building block of the field extractors.

Buyers' forms print the same facts under different labels and in different shapes: a
ruled grid with the label beside its value (``PO Number | PO-ALPHA-1001``), a heading
with its value below (``Vendor`` over a block of address lines), or a running line
(``Order No. PO-BETA-2001 Amendment No. 00 Dated May 26, 2026``). :class:`DocumentText`
finds a value by the label that names it, in any of those shapes, and keeps where it was
printed so the grounding guard can cite it.

Labels are compared after :func:`normalize_label`, so ``"Order No."``, ``"ORDER NO"`` and
``"order no:"`` are one label. No label is ever matched approximately.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from releasegate_core.evidence import BBox
from releasegate_docai.pages import Page, Word
from releasegate_docai.tables import Table, TableCell, union_bbox


def normalize_label(text: str) -> str:
    """Lower-case words and digits only: ``"Seller's representative:"`` gives
    ``"seller s representative"`` and ``"PO #"`` gives ``"po"``."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower().replace("&", " and ")))


@dataclass(frozen=True, slots=True)
class Located:
    """Text as printed, with the page and the box it is printed in."""

    text: str
    page: int
    bbox: BBox


@dataclass(frozen=True, slots=True)
class Line:
    page: int
    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def located(self) -> Located:
        return Located(self.text, self.page, union_bbox([w.bbox for w in self.words]))


def _cell_located(table: Table, cell: TableCell) -> Located:
    box = cell.text_bbox or cell.bbox
    return Located(cell.text, table.page, box)


def first_line(table: Table, cell: TableCell) -> Located:
    """The first printed line of a cell: a company name above its address lines."""
    first = cell.words[0].line
    words = [w for w in cell.words if w.line == first and w.block == cell.words[0].block]
    return Located(" ".join(w.text for w in words), table.page, union_bbox([w.bbox for w in words]))


class DocumentText:
    """The pages and tables of one document, searchable by label."""

    def __init__(
        self, pages: Sequence[Page], tables: Sequence[Table], known_labels: Iterable[str] = ()
    ) -> None:
        self.pages = pages
        self.tables = tables
        self.known_labels = frozenset(normalize_label(label) for label in known_labels)
        self.lines = [
            Line(page.number, tuple(words)) for page in pages for words in page.lines() if words
        ]

    def _is_label(self, cell: TableCell) -> bool:
        text = cell.text.strip()
        return text.endswith(":") or normalize_label(text) in self.known_labels

    def cell_values(self, labels: Iterable[str], *, first_line_only: bool = False) -> list[Located]:
        """Values of table cells labelled by one of ``labels``, in page order.

        The value is the first non-empty cell to the right of the label, unless that cell
        is itself a label; then it is the cell below (a heading over its value). Column
        headings of a table with a header row (``Rev`` over a revision history) name a
        column, not one value, and are skipped.
        """
        wanted = {normalize_label(label) for label in labels}
        found: list[Located] = []
        for table in self.tables:
            for cell in table.cells:
                if cell.row < table.header_rows:
                    continue
                if not cell.text or normalize_label(cell.text) not in wanted:
                    continue
                value = self._right_of(table, cell)
                if value is None or self._is_label(value):
                    value = self._below(table, cell)
                if value is None or not value.words or self._is_label(value):
                    continue
                found.append(
                    first_line(table, value) if first_line_only else _cell_located(table, value)
                )
        return found

    @staticmethod
    def _right_of(table: Table, cell: TableCell) -> TableCell | None:
        for column in range(cell.column + 1, table.n_columns):
            other = table.cell(cell.row, column)
            if other is not None and other.text:
                return other
        return None

    @staticmethod
    def _below(table: Table, cell: TableCell) -> TableCell | None:
        other = table.cell(cell.row + 1, cell.column)
        return other if other is not None and other.text else None

    def line_matches(self, pattern: re.Pattern[str]) -> list[tuple[re.Match[str], Line]]:
        """Every line where ``pattern`` matches, in reading order."""
        return [(m, line) for line in self.lines for m in pattern.finditer(line.text)]

    def first_page_lines(self, count: int) -> list[Line]:
        first = min((line.page for line in self.lines), default=1)
        return [line for line in self.lines if line.page == first][:count]


__all__ = ["DocumentText", "Line", "Located", "first_line", "normalize_label"]
