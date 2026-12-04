"""Cells, sheets and spreadsheets, each cell able to cite itself.

A :class:`Cell` keeps its stored value, the text it displays and its place: document,
sheet, 1-based row and column letter. Its :meth:`Cell.evidence` is the citation every
value read from it carries, quoting the displayed text.

A merged range shows one value across several cells. Every cell of the range shows the
anchor's (top-left) value, as a reader sees it, and cites the anchor, where the text is
actually stored. ``merged_from`` names the anchor.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal

from openpyxl.utils.cell import column_index_from_string, coordinate_from_string, get_column_letter
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from releasegate_core.enums import EvidenceKind, ExtractionMethod
from releasegate_core.evidence import Evidence

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
ColumnLetter = Annotated[str, Field(pattern=r"^[A-Z]{1,3}$")]
CellValue = bool | int | float | datetime | date | str | None
"""Stored value. ``bool`` comes first so pydantic never turns ``True`` into ``1``."""


class SpreadsheetError(ValueError):
    """Raised when a file is not a readable workbook or CSV table."""


class CellKind(StrEnum):
    EMPTY = "empty"
    TEXT = "text"
    NUMBER = "number"
    BOOLEAN = "boolean"
    DATE = "date"
    """A real date cell: ``value`` is a ``date`` or, with a time of day, a ``datetime``."""
    ERROR = "error"
    """An Excel error such as ``#N/A`` or ``#REF!``; ``value`` and ``text`` hold it."""
    FORMULA = "formula"
    """A formula with no cached result (the file was never recalculated): nothing to read."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Cell(_Model):
    doc_id: Annotated[str, Field(min_length=1)]
    sha256: Sha256
    sheet: Annotated[str, Field(min_length=1)]
    row: Annotated[int, Field(ge=1)]
    column: ColumnLetter
    kind: CellKind = CellKind.EMPTY
    value: CellValue = None
    text: str = ""
    """What the cell displays, rendered from ``value`` and ``number_format``."""
    number_format: str = "General"
    formula: str | None = None
    """The formula, when the cell holds one (its cached result is ``value``)."""
    merged_from: str | None = None
    """Reference of the merged range's anchor (``A5``) when this cell shows its value."""

    @property
    def ref(self) -> str:
        """The A1-style reference, for example ``C7``."""
        return f"{self.column}{self.row}"

    @property
    def column_index(self) -> int:
        return column_index_from_string(self.column)

    @property
    def is_blank(self) -> bool:
        return self.kind is CellKind.EMPTY

    @property
    def label(self) -> str:
        """Where the cell is, for messages: ``'P&D log'!N6``."""
        return f"'{self.sheet}'!{self.ref}"

    def evidence(self) -> Evidence:
        """The citation of the displayed text. Raises ``ValueError`` when nothing shows."""
        if not self.text.strip():
            raise ValueError(f"{self.label} displays nothing to cite")
        row, column = self.row, self.column
        if self.merged_from is not None:
            column, row = coordinate_from_string(self.merged_from)
        return Evidence(
            kind=EvidenceKind.DOCUMENT,
            doc_id=self.doc_id,
            sha256=self.sha256,
            sheet=self.sheet,
            row=row,
            column=column,
            quote=self.text.strip(),
            method=ExtractionMethod.SPREADSHEET,
        )


class MergedRange(_Model):
    min_row: Annotated[int, Field(ge=1)]
    min_column: Annotated[int, Field(ge=1)]
    max_row: Annotated[int, Field(ge=1)]
    max_column: Annotated[int, Field(ge=1)]

    @property
    def anchor(self) -> str:
        return f"{get_column_letter(self.min_column)}{self.min_row}"

    @property
    def width(self) -> int:
        return self.max_column - self.min_column + 1

    def contains(self, row: int, column: int) -> bool:
        return self.min_row <= row <= self.max_row and self.min_column <= column <= self.max_column


class Sheet(_Model):
    """One worksheet. Only non-blank cells are stored; :meth:`cell` fills in blanks."""

    doc_id: Annotated[str, Field(min_length=1)]
    sha256: Sha256
    name: Annotated[str, Field(min_length=1)]
    index: Annotated[int, Field(ge=0)]
    cells: list[Cell] = Field(default_factory=list[Cell])
    """Non-blank cells in row-major order."""
    merged: list[MergedRange] = Field(default_factory=list[MergedRange])
    _grid: dict[tuple[int, int], Cell] = PrivateAttr(default_factory=dict[tuple[int, int], Cell])

    def model_post_init(self, context: object, /) -> None:
        self._grid = {(cell.row, cell.column_index): cell for cell in self.cells}

    @property
    def max_row(self) -> int:
        return max((cell.row for cell in self.cells), default=0)

    @property
    def max_column(self) -> int:
        return max((cell.column_index for cell in self.cells), default=0)

    @property
    def is_empty(self) -> bool:
        return not self.cells

    def cell(self, row: int, column: int | str) -> Cell:
        """The cell at ``row`` and ``column`` (index or letter); blank if nothing is there."""
        index = column_index_from_string(column) if isinstance(column, str) else column
        found = self._grid.get((row, index))
        if found is not None:
            return found
        return Cell(
            doc_id=self.doc_id,
            sha256=self.sha256,
            sheet=self.name,
            row=row,
            column=get_column_letter(index),
        )

    def row(self, number: int, last_column: int | None = None) -> list[Cell]:
        """Cells of one row from column A to ``last_column`` (default: the sheet's last)."""
        width = self.max_column if last_column is None else last_column
        return [self.cell(number, column) for column in range(1, width + 1)]

    def merge_at(self, row: int, column: int) -> MergedRange | None:
        return next((m for m in self.merged if m.contains(row, column)), None)


class Spreadsheet(_Model):
    """A workbook or CSV file, read into cells that cite the document."""

    doc_id: Annotated[str, Field(min_length=1)]
    sha256: Sha256
    file_name: str | None = None
    format: Literal["xlsx", "csv"]
    sheets: list[Sheet]

    def sheet(self, name: str) -> Sheet | None:
        """A sheet by name, ignoring case and surrounding spaces."""
        wanted = name.strip().casefold()
        return next((s for s in self.sheets if s.name.strip().casefold() == wanted), None)
