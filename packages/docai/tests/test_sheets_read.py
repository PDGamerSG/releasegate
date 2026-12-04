"""The spreadsheet reader: every displayed cell cites its sheet, row and column."""

from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl.worksheet.worksheet import Worksheet

from releasegate_core.enums import ExtractionMethod
from releasegate_docai.sheets import CellKind, SpreadsheetError, read_spreadsheet

from .sheet_builders import cache_formula_result, xlsx

ROOT = Path(__file__).resolve().parents[3]
SYNTHETIC = sorted((ROOT / "data" / "synthetic").glob("*/project/*.xlsx"))


@pytest.mark.parametrize("path", SYNTHETIC, ids=lambda p: p.name)
def test_every_displayed_cell_of_a_synthetic_workbook_cites_itself(path: Path) -> None:
    book = read_spreadsheet(path.name, path.read_bytes(), doc_id=path.stem)
    assert book.format == "xlsx"
    cited = 0
    for sheet in book.sheets:
        for cell in sheet.cells:
            if not cell.text.strip():
                continue
            evidence = cell.evidence()
            assert evidence.sheet == sheet.name
            assert evidence.row == cell.row or cell.merged_from is not None
            assert evidence.column is not None
            assert evidence.quote == cell.text.strip()
            assert evidence.method is ExtractionMethod.SPREADSHEET
            cited += 1
    assert cited > 20


def test_synthetic_workbooks_exist() -> None:
    assert len(SYNTHETIC) >= 6


def test_dates_and_numbers_keep_their_types() -> None:
    def fill(ws: Worksheet) -> None:
        ws.append(["Name", "Due", "Amount"])
        ws.append(["A", "2026-03-16", 1250000.5])

    book = read_spreadsheet("book.xlsx", xlsx(fill), doc_id="book")
    sheet = book.sheets[0]
    assert sheet.cell(2, "C").kind is CellKind.NUMBER
    assert sheet.cell(2, "B").text == "2026-03-16"


def test_merged_cells_cite_the_anchor() -> None:
    def fill(ws: Worksheet) -> None:
        ws["A1"] = "Title over three columns"
        ws.merge_cells("A1:C1")

    book = read_spreadsheet("merged.xlsx", xlsx(fill), doc_id="merged")
    cell = book.sheets[0].cell(1, "C")
    assert cell.merged_from == "A1"
    assert cell.evidence().column == "A"


def test_formula_with_cached_result_is_read_and_without_is_flagged() -> None:
    def fill(ws: Worksheet) -> None:
        ws["A1"] = 2
        ws["A2"] = "=A1*2"

    raw = xlsx(fill)
    uncached = read_spreadsheet("f.xlsx", raw, doc_id="f").sheets[0].cell(2, "A")
    assert uncached.kind is CellKind.FORMULA
    cached = read_spreadsheet("f.xlsx", cache_formula_result(raw, "A1*2", "4"), doc_id="f")
    assert cached.sheets[0].cell(2, "A").text == "4"


def test_csv_with_bom_and_semicolons() -> None:
    data = "﻿Name;Role;Limit\nAda Quill;buyer;1,000\n".encode()
    book = read_spreadsheet("authority.csv", data, doc_id="csv-1")
    assert book.format == "csv"
    sheet = book.sheets[0]
    assert sheet.cell(1, "A").text == "Name"
    assert sheet.cell(2, "C").text == "1,000"
    assert sheet.cell(2, "B").evidence().row == 2


def test_unknown_format_is_rejected() -> None:
    with pytest.raises(SpreadsheetError):
        read_spreadsheet("notes.pdf", b"%PDF-1.7", doc_id="x")


def test_corrupt_workbook_is_rejected() -> None:
    with pytest.raises(SpreadsheetError):
        read_spreadsheet("broken.xlsx", b"PK\x03\x04 not really", doc_id="x")
