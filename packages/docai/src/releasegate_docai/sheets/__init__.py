"""Spreadsheet ingestion: xlsx and CSV files read into cells that cite themselves.

Every cell knows its document, sheet, 1-based row and column letter, and the text it
displays, so any value read from it carries a citation a reviewer can open.
"""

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
from releasegate_docai.sheets.read import read_csv, read_spreadsheet, read_xlsx

__all__ = [
    "Cell",
    "CellKind",
    "CellValue",
    "MergedRange",
    "Sheet",
    "Spreadsheet",
    "SpreadsheetError",
    "display_text",
    "read_csv",
    "read_spreadsheet",
    "read_xlsx",
]
