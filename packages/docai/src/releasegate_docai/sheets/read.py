"""Read xlsx workbooks and CSV files into cited cells.

Workbooks are read twice through openpyxl: once for the values Excel last calculated
(``data_only``) and once for the formulas, so a formula whose result was never saved is
reported as such instead of looking like an empty cell. Every sheet is read, values not
formulas, with merged ranges filled from their anchor.

CSV files are UTF-8 (a byte-order mark is dropped) or UTF-16 with a byte-order mark;
anything else is read as Windows-1252, the encoding Excel writes on Windows. The
delimiter is sniffed among comma, semicolon, tab and pipe. Every CSV cell is text, and a
CSV file is one sheet named after the file stem (``csv`` without a name).
"""

from __future__ import annotations

import codecs
import csv
import hashlib
import io
import warnings
import zipfile
from datetime import date, datetime, time, timedelta
from pathlib import PurePath

from openpyxl import load_workbook
from openpyxl.cell.cell import Cell as XlCell
from openpyxl.cell.cell import MergedCell
from openpyxl.utils.cell import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.worksheet import Worksheet

from releasegate_core.ids import content_id
from releasegate_docai.sheets.model import (
    Cell,
    CellKind,
    CellValue,
    MergedRange,
    Sheet,
    Spreadsheet,
    SpreadsheetError,
)
from releasegate_docai.sheets.numfmt import display_text

XLSX_SUFFIXES = frozenset({".xlsx", ".xlsm"})
CSV_SUFFIXES = frozenset({".csv", ".tsv", ".txt"})
DELIMITERS = ",;\t|"
SNIFF_BYTES = 64_000
_TIME_CODES = ("h", "s", "am/pm")


def _has_time(number_format: str) -> bool:
    code = number_format.casefold()
    return any(token in code for token in _TIME_CODES)


def _typed(value: object, number_format: str) -> tuple[CellKind, CellValue]:
    """Kind and stored value of a cached cell value."""
    if value is None:
        return CellKind.EMPTY, None
    if isinstance(value, bool):
        return CellKind.BOOLEAN, value
    if isinstance(value, int | float):
        return CellKind.NUMBER, value
    if isinstance(value, datetime):
        midnight = value.time() == time()
        if midnight and not _has_time(number_format):
            return CellKind.DATE, value.date()
        return CellKind.DATE, value
    if isinstance(value, date):
        return CellKind.DATE, value
    text = str(value)
    return (CellKind.TEXT, text) if text.strip() else (CellKind.EMPTY, None)


def _formula(cell: XlCell | MergedCell | None) -> str | None:
    if cell is None or isinstance(cell, MergedCell) or cell.data_type != "f":
        return None
    raw: object = cell.value
    text: object = getattr(raw, "text", raw)  # ArrayFormula keeps its text in .text
    return str(text)


def _xlsx_cell(
    sheet_name: str, cell: XlCell, formula: str | None, doc_id: str, sha256: str
) -> Cell | None:
    number_format = str(cell.number_format or "General")
    raw: object = cell.value
    if cell.data_type == "e":
        kind, value, text = CellKind.ERROR, str(raw), str(raw)
    elif raw is None and formula is not None:
        kind, value, text = CellKind.FORMULA, None, ""
    elif isinstance(raw, time | timedelta):
        # A time of day or a duration is kept as displayed; no rule reads it as a date.
        text = display_text(raw, number_format) if isinstance(raw, time) else str(raw)
        kind, value = CellKind.TEXT, text
    else:
        kind, value = _typed(raw, number_format)
        text = display_text(value, number_format)
    if kind is CellKind.EMPTY:
        return None
    return Cell(
        doc_id=doc_id,
        sha256=sha256,
        sheet=sheet_name,
        row=cell.row,
        column=get_column_letter(cell.column),
        kind=kind,
        value=value,
        text=text,
        number_format=number_format,
        formula=formula,
    )


def _fill_merged(cells: dict[tuple[int, int], Cell], merged: list[MergedRange]) -> None:
    """Show each merged range's anchor value in every cell of the range."""
    for merge in merged:
        anchor = cells.get((merge.min_row, merge.min_column))
        if anchor is None:
            continue
        for row in range(merge.min_row, merge.max_row + 1):
            for column in range(merge.min_column, merge.max_column + 1):
                if (row, column) == (merge.min_row, merge.min_column):
                    continue
                cells[(row, column)] = anchor.model_copy(
                    update={
                        "row": row,
                        "column": get_column_letter(column),
                        "merged_from": anchor.ref,
                    }
                )


def _xlsx_sheet(
    index: int, values: Worksheet, formulas: Worksheet, doc_id: str, sha256: str
) -> Sheet:
    merged = [
        MergedRange(
            min_row=m.min_row, min_column=m.min_col, max_row=m.max_row, max_column=m.max_col
        )
        for m in values.merged_cells.ranges
    ]
    cells: dict[tuple[int, int], Cell] = {}
    for row in values.iter_rows():
        for raw in row:
            if isinstance(raw, MergedCell):
                continue
            formula = _formula(formulas.cell(row=raw.row, column=raw.column))
            cell = _xlsx_cell(values.title, raw, formula, doc_id, sha256)
            if cell is not None:
                cells[(cell.row, cell.column_index)] = cell
    _fill_merged(cells, merged)
    return Sheet(
        doc_id=doc_id,
        sha256=sha256,
        name=values.title,
        index=index,
        cells=[cells[key] for key in sorted(cells)],
        merged=merged,
    )


def read_xlsx(
    data: bytes, *, doc_id: str | None = None, file_name: str | None = None
) -> Spreadsheet:
    """Every worksheet of an xlsx workbook. Raises :class:`SpreadsheetError` if unreadable."""
    sha256 = hashlib.sha256(data).hexdigest()
    doc_id = doc_id or content_id(sha256)
    try:
        with warnings.catch_warnings():
            # openpyxl warns about extensions it skips (data validation, slicers); the
            # cell values it reads are unaffected.
            warnings.simplefilter("ignore")
            values = load_workbook(io.BytesIO(data), data_only=True)
            formulas = load_workbook(io.BytesIO(data), data_only=False)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError, ValueError) as exc:
        raise SpreadsheetError(f"not a readable xlsx workbook: {exc}") from exc
    sheets = [
        _xlsx_sheet(index, sheet, formulas[sheet.title], doc_id, sha256)
        for index, sheet in enumerate(values.worksheets)
    ]
    return Spreadsheet(
        doc_id=doc_id, sha256=sha256, file_name=file_name, format="xlsx", sheets=sheets
    )


def _decode(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _dialect(text: str) -> type[csv.Dialect] | str:
    sample = text[:SNIFF_BYTES]
    try:
        return csv.Sniffer().sniff(sample, delimiters=DELIMITERS)
    except csv.Error:
        return "excel"


def read_csv(
    data: bytes, *, doc_id: str | None = None, file_name: str | None = None
) -> Spreadsheet:
    """A CSV file as one sheet of text cells."""
    sha256 = hashlib.sha256(data).hexdigest()
    doc_id = doc_id or content_id(sha256)
    text = _decode(data)
    sheet_name = PurePath(file_name).stem if file_name else "csv"
    cells: list[Cell] = []
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), _dialect(text)))
    except csv.Error as exc:
        raise SpreadsheetError(f"not a readable CSV file: {exc}") from exc
    for row_number, row in enumerate(rows, start=1):
        for column_number, raw in enumerate(row, start=1):
            if not raw.strip():
                continue
            cells.append(
                Cell(
                    doc_id=doc_id,
                    sha256=sha256,
                    sheet=sheet_name or "csv",
                    row=row_number,
                    column=get_column_letter(column_number),
                    kind=CellKind.TEXT,
                    value=raw,
                    text=raw.strip(),
                )
            )
    sheet = Sheet(doc_id=doc_id, sha256=sha256, name=sheet_name or "csv", index=0, cells=cells)
    return Spreadsheet(
        doc_id=doc_id, sha256=sha256, file_name=file_name, format="csv", sheets=[sheet]
    )


def read_spreadsheet(name: str, data: bytes, *, doc_id: str | None = None) -> Spreadsheet:
    """Read a workbook or CSV file, choosing the reader by the file name's suffix.

    ``doc_id`` defaults to the content id of the bytes (``doc_`` plus the sha256 prefix).
    Raises :class:`SpreadsheetError` for an unsupported or unreadable file; legacy binary
    ``.xls`` workbooks are not read.
    """
    suffix = PurePath(name).suffix.casefold()
    if suffix in XLSX_SUFFIXES:
        return read_xlsx(data, doc_id=doc_id, file_name=name)
    if suffix in CSV_SUFFIXES:
        return read_csv(data, doc_id=doc_id, file_name=name)
    raise SpreadsheetError(f"{name!r} is not an xlsx or CSV file")
