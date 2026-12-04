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
from releasegate_docai.sheets.table import (
    SheetRow,
    SheetTable,
    find_header_row,
    find_table,
    normalize_header,
    read_bool,
    read_date,
    read_decimal,
    read_int,
    read_text,
)

__all__ = [
    "Cell",
    "CellKind",
    "CellValue",
    "MergedRange",
    "Sheet",
    "SheetRow",
    "SheetTable",
    "Spreadsheet",
    "SpreadsheetError",
    "display_text",
    "find_header_row",
    "find_table",
    "normalize_header",
    "read_bool",
    "read_csv",
    "read_date",
    "read_decimal",
    "read_int",
    "read_spreadsheet",
    "read_text",
    "read_xlsx",
]
