"""Header detection and typed cell reading, with issues for ambiguous cells."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl.worksheet.worksheet import Worksheet

from releasegate_core.records import ExtractionIssue, Grounded
from releasegate_docai.sheets import Sheet, read_spreadsheet
from releasegate_docai.sheets.table import (
    find_table,
    normalize_header,
    read_bool,
    read_date,
    read_decimal,
    read_int,
    read_text,
)

from .sheet_builders import xlsx

ROOT = Path(__file__).resolve().parents[3]


def table_of(*rows: list[object]) -> Sheet:
    def fill(ws: Worksheet) -> None:
        for row in rows:
            ws.append(row)

    book = read_spreadsheet("t.xlsx", xlsx(fill), doc_id="t")
    return book.sheets[0]


def test_normalize_header() -> None:
    assert normalize_header("Lead time (working days)") == "lead time working days"
    assert normalize_header("  Submittal no. ") == "submittal no"
    assert normalize_header("P&D") == "p and d"


def test_header_below_title_rows_is_found() -> None:
    sheet = table_of(
        ["Approval authority matrix"],
        ["Issued 2026-03-16"],
        [],
        ["Name", "Role", "Value limit (USD)"],
        ["Ada Quill", "buyer", 1000],
        ["Ben Ode", "engineer of record", "No limit"],
        [],
        ["Notes", "not part of the table"],
    )
    table = find_table(sheet)
    assert table is not None
    assert table.header_row == 4
    assert [r.row for r in table.rows] == [5, 6]
    assert table.has("Name", "Role", "Value limit (USD)")
    cell = table.rows[1].get("value limit usd")
    assert cell is not None
    assert cell.text == "No limit"


def test_expected_labels_pick_the_right_header() -> None:
    sheet = table_of(
        ["Summary", "Totals"], ["x", "y"], ["Tag", "PO number", "ROS date"], ["A", "B", "C"]
    )
    table = find_table(sheet, expected=["Tag", "PO number", "ROS date"])
    assert table is not None
    assert table.header_row == 3


def test_no_header_gives_none() -> None:
    assert find_table(table_of(["just a title"])) is None


def test_typed_reads_cite_the_cell() -> None:
    sheet = table_of(
        ["Due", "Amount", "Count", "Flag", "Name"],
        ["2026-03-16", "$1,250,000.00", "220", "Y", "  Ada Quill "],
    )
    table = find_table(sheet)
    assert table is not None
    row = table.rows[0]
    due = read_date(row.get("Due"), "due")
    assert isinstance(due, Grounded)
    assert due.value == date(2026, 3, 16)
    assert due.evidence.row == 2
    assert due.evidence.column == "A"
    amount = read_decimal(row.get("Amount"), "amount", unit="USD")
    assert isinstance(amount, Grounded)
    assert amount.value == Decimal("1250000.00")
    assert amount.unit == "USD"
    count = read_int(row.get("Count"), "count")
    assert isinstance(count, Grounded)
    assert count.value == 220
    flag = read_bool(row.get("Flag"), "flag")
    assert isinstance(flag, Grounded)
    assert flag.value is True
    name = read_text(row.get("Name"), "name")
    assert isinstance(name, Grounded)
    assert name.value == "Ada Quill"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("16/03/2026", date(2026, 3, 16)),
        ("03/16/2026", date(2026, 3, 16)),
        ("05/05/2026", date(2026, 5, 5)),
        ("16 Mar 2026", date(2026, 3, 16)),
        ("March 16, 2026", date(2026, 3, 16)),
        ("2026-3-6", date(2026, 3, 6)),
    ],
)
def test_unambiguous_written_dates(text: str, expected: date) -> None:
    sheet = table_of(["Date", "Other"], [text, "x"])
    result = read_date(sheet.cell(2, "A"), "date")
    assert isinstance(result, Grounded)
    assert result.value == expected


@pytest.mark.parametrize(
    ("text", "reason"),
    [("03/04/2026", "ambiguous"), ("31/02/2026", "not_a_date"), ("next Tuesday", "not_a_date")],
)
def test_ambiguous_or_invalid_dates_are_issues(text: str, reason: str) -> None:
    sheet = table_of(["Date", "Other"], [text, "x"])
    result = read_date(sheet.cell(2, "A"), "date")
    assert isinstance(result, ExtractionIssue)
    assert result.reason == reason
    assert result.detail is not None
    assert "A2" in result.detail


@pytest.mark.parametrize(
    ("text", "reason"),
    [("38-44", "ambiguous"), ("No limit", "not_a_number"), ("12 or 14", "ambiguous")],
)
def test_numbers_that_are_not_one_number_are_issues(text: str, reason: str) -> None:
    sheet = table_of(["Value", "Other"], [text, "x"])
    result = read_decimal(sheet.cell(2, "A"), "value")
    assert isinstance(result, ExtractionIssue)
    assert result.reason == reason


def test_fractional_value_is_not_rounded_to_an_int() -> None:
    sheet = table_of(["Days", "Other"], ["12.5", "x"])
    result = read_int(sheet.cell(2, "A"), "days")
    assert isinstance(result, ExtractionIssue)
    assert result.reason == "not_a_whole_number"


def test_blank_cells_are_none_never_false_or_zero() -> None:
    sheet = table_of(["Flag", "Amount", "Name"], [None, None, "x"])
    assert read_bool(sheet.cell(2, "A"), "flag") is None
    assert read_decimal(sheet.cell(2, "B"), "amount") is None
    assert read_bool(None, "flag") is None


def test_unclear_yes_no_is_an_issue() -> None:
    sheet = table_of(["Flag", "Other"], ["maybe", "x"])
    result = read_bool(sheet.cell(2, "A"), "flag")
    assert isinstance(result, ExtractionIssue)
    assert result.reason == "ambiguous"


def test_synthetic_pd_log_rows_read_with_citations() -> None:
    path = ROOT / "data" / "synthetic" / "ALPHA" / "project" / "ALPHA_PD_log.xlsx"
    book = read_spreadsheet(path.name, path.read_bytes(), doc_id="pd-log")
    sheet = book.sheet("P&D log")
    assert sheet is not None
    table = find_table(sheet, expected=["Tag", "PO number", "ROS date"])
    assert table is not None
    tags = [read_text(row.get("Tag"), "tag") for row in table.rows]
    assert all(isinstance(t, Grounded) for t in tags)
    ros = [read_date(row.get("ROS date"), "ros_date") for row in table.rows]
    assert all(isinstance(r, Grounded) for r in ros)
    for value in ros:
        assert isinstance(value, Grounded)
        assert value.evidence.sheet == "P&D log"
        assert value.evidence.column is not None
