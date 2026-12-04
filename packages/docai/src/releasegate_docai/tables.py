"""Tables on the page model: cells with bounding boxes and the words printed in them.

Two engines find tables (ADR 0002):

* ``ruled``: tables drawn with rules or cell borders. PyMuPDF's ``find_tables`` builds
  the grid from the vector graphics (:func:`releasegate_docai.pdf.ruled_tables`).
* ``aligned``: borderless tables, or tables with only horizontal rules. They are rebuilt
  from the word model by column alignment (:mod:`releasegate_docai.table_align`), so the
  same engine also reads OCR pages, which have words but no vector graphics.

Either way, the text of a cell is made of the page's own :class:`~releasegate_docai.pages.Word`
objects, so every cell can be cited with the exact words that print it, in the same
coordinates (PDF points, origin at the top-left) as every other citation.

The first row is a header when it reads as column headings
(:func:`~releasegate_docai.table_headers.is_header_row`). Each heading is normalized to a
:class:`~releasegate_docai.table_headers.ColumnRole`; an unknown heading keeps its printed
text with no role, and :attr:`Table.unknown_headers` reports it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.enums import ExtractionMethod
from releasegate_core.evidence import BBox, Evidence
from releasegate_docai import pdf
from releasegate_docai.pages import Page, TextSource, Word, read_pdf
from releasegate_docai.table_align import aligned_grids
from releasegate_docai.table_grid import Grid, Slot, centre, inside, ruled_grid
from releasegate_docai.table_headers import (
    ColumnRole,
    TableKind,
    column_role,
    is_header_row,
    table_kind,
)

TableSource = Literal["ruled", "aligned"]

MIN_ROWS = 2
MIN_COLUMNS = 2
"""A grid smaller than two by two is a box or a line of text, not a table."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def union_bbox(boxes: list[BBox]) -> BBox:
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


class TableCell(_Model):
    row: Annotated[int, Field(ge=0)]
    column: Annotated[int, Field(ge=0)]
    bbox: BBox
    """The cell's area on the page: its ruled rectangle, or its row and column extent."""
    words: list[Word]
    """The words printed in the cell, in reading order. Empty for an empty cell."""
    text: str
    """The words joined by single spaces, as printed. Empty for an empty cell."""

    @model_validator(mode="after")
    def _text_is_the_words(self) -> Self:
        if self.text != " ".join(w.text for w in self.words):
            raise ValueError("cell text must be its words joined by single spaces")
        x0, y0, x1, y1 = self.bbox
        if x1 < x0 or y1 < y0:
            raise ValueError("bbox must be (x0, y0, x1, y1) with x1 >= x0 and y1 >= y0")
        return self

    @classmethod
    def of(cls, row: int, column: int, bbox: BBox, words: list[Word]) -> TableCell:
        return cls(
            row=row, column=column, bbox=bbox, words=words, text=" ".join(w.text for w in words)
        )

    @property
    def text_bbox(self) -> BBox | None:
        """The tight box around the cell's words, for highlighting a citation."""
        return union_bbox([w.bbox for w in self.words]) if self.words else None


class TableColumn(_Model):
    index: Annotated[int, Field(ge=0)]
    heading: str | None = None
    """The heading as printed, when the table has a header row."""
    role: ColumnRole | None = None
    """``None`` when there is no heading, or when its wording is unknown."""


class Table(_Model):
    page: Annotated[int, Field(ge=1)]
    bbox: BBox
    source: TableSource
    text_source: TextSource = "text_layer"
    n_rows: Annotated[int, Field(ge=MIN_ROWS)]
    n_columns: Annotated[int, Field(ge=MIN_COLUMNS)]
    header_rows: Annotated[int, Field(ge=0, le=1)]
    columns: list[TableColumn]
    kind: TableKind
    cells: list[TableCell]
    """Row by row. A grid slot covered by a merged cell has no entry."""

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if [c.index for c in self.columns] != list(range(self.n_columns)):
            raise ValueError("columns must list every column index in order")
        slots = [(c.row, c.column) for c in self.cells]
        if len(set(slots)) != len(slots):
            raise ValueError("two cells share a grid slot")
        if any(r >= self.n_rows or c >= self.n_columns for r, c in slots):
            raise ValueError("a cell lies outside the grid")
        return self

    def cell(self, row: int, column: int) -> TableCell | None:
        for cell in self.cells:
            if cell.row == row and cell.column == column:
                return cell
        return None

    def row(self, row: int) -> list[TableCell | None]:
        """One row, column by column, with ``None`` for merged slots."""
        return [self.cell(row, column) for column in range(self.n_columns)]

    def body(self) -> list[list[TableCell | None]]:
        """The rows below the header."""
        return [self.row(r) for r in range(self.header_rows, self.n_rows)]

    def column_of(self, role: ColumnRole) -> int | None:
        """The first column with this role, or ``None``."""
        for column in self.columns:
            if column.role is role:
                return column.index
        return None

    @property
    def unknown_headers(self) -> list[str]:
        """Headings kept as printed because their wording names no known column."""
        return [c.heading for c in self.columns if c.heading and c.role is None]

    def evidence(self, cell: TableCell, *, doc_id: str, sha256: str) -> Evidence:
        """A citation for one cell: its page, the box around its words and their text."""
        if not cell.words:
            raise ValueError(f"cell ({cell.row}, {cell.column}) is empty and cannot be cited")
        method = (
            ExtractionMethod.NATIVE_TEXT
            if self.text_source == "text_layer"
            else ExtractionMethod.OCR
        )
        return Evidence(
            doc_id=doc_id,
            sha256=sha256,
            page=self.page,
            bbox=cell.text_bbox,
            quote=cell.text,
            method=method,
        )


def build_table(page: Page, grid: Grid, source: TableSource) -> Table | None:
    """A table from a grid of slots, or ``None`` when it is smaller than two by two.

    Rows and columns with no words at all are dropped first, so a ruled box drawn around a
    figure, or a spacer column, does not count.
    """

    def filled(row: list[Slot | None], column: int) -> bool:
        slot = row[column] if column < len(row) else None
        return slot is not None and bool(slot.words)

    rows = [row for row in grid if any(filled(row, c) for c in range(len(row)))]
    width = max((len(row) for row in rows), default=0)
    keep = [c for c in range(width) if any(filled(row, c) for row in rows)]
    if len(rows) < MIN_ROWS or len(keep) < MIN_COLUMNS:
        return None
    cells = [
        TableCell.of(r, c, slot.bbox, slot.words)
        for r, row in enumerate(rows)
        for c, original in enumerate(keep)
        if original < len(row) and (slot := row[original]) is not None
    ]
    headings = {cell.column: cell.text for cell in cells if cell.row == 0}
    has_header = is_header_row([headings.get(c, "") for c in range(len(keep))])
    columns = [
        TableColumn(index=c, heading=headings.get(c) or None, role=column_role(headings.get(c, "")))
        if has_header
        else TableColumn(index=c)
        for c in range(len(keep))
    ]
    return Table(
        page=page.number,
        bbox=union_bbox([cell.bbox for cell in cells]),
        source=source,
        text_source=page.source,
        n_rows=len(rows),
        n_columns=len(keep),
        header_rows=1 if has_header else 0,
        columns=columns,
        kind=table_kind([c.role for c in columns], has_header=has_header, columns=len(keep)),
        cells=cells,
    )


def page_tables(page: Page, ruled: Sequence[pdf.RawTable] = ()) -> list[Table]:
    """The tables of one page, top to bottom.

    Ruled grids are filled with the page's words first. The words they do not claim are
    then searched for borderless tables. An OCR page has no drawn grids, so ``ruled`` is
    empty and only alignment applies.
    """
    tables: list[Table] = []
    for raw in ruled:
        table = build_table(page, ruled_grid(page.words, raw), "ruled")
        if table is not None:
            tables.append(table)
    claimed = [t.bbox for t in tables]
    lines = [
        [w for w in line if not any(inside(centre(w), box) for box in claimed)]
        for line in page.lines()
    ]
    for grid in aligned_grids(lines):
        table = build_table(page, grid, "aligned")
        if table is not None:
            tables.append(table)
    return sorted(tables, key=lambda t: (t.bbox[1], t.bbox[0]))


def extract_tables(data: bytes, pages: Sequence[Page] | None = None) -> list[Table]:
    """Every table of a PDF, page by page and top to bottom.

    Pass the pages already read with :func:`~releasegate_docai.pages.read_pdf` to reuse
    them; cells then hold those very words. Raises ``ValueError`` if the PDF is unreadable
    or the pages do not belong to it.
    """
    read = list(pages) if pages is not None else read_pdf(data)
    ruled = pdf.ruled_tables(data)
    if [p.number for p in read] != list(range(1, len(ruled) + 1)):
        raise ValueError(f"expected pages 1-{len(ruled)} of this PDF")
    return [
        table for page, raw in zip(read, ruled, strict=True) for table in page_tables(page, raw)
    ]
