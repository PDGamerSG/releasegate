from __future__ import annotations

import io
from datetime import date, datetime
from typing import Any

import pytest
from openpyxl import load_workbook

from releasegate_synth.documents.pd_log import (
    ACTIVITY_HEADER,
    LOG_HEADER,
    SYNTHETIC_NOTE,
    PackageDetails,
    render_pd_log,
)
from releasegate_synth.schedule import PACKAGE_STEP_CODES, PACKAGE_STEPS, compute_cpm, dated

from .conftest import sample_schedule

DETAILS = {
    "SWGR-A": PackageDetails(
        spec_section="26 23 00",
        supplier="Synthetic switchgear supplier",
        po_number="PO-ALPHA-1001",
        submittal_number="26 23 00-003",
        status="Approved as noted",
    )
}


def _rows(data: bytes, sheet: str, first: str) -> list[dict[str, Any]]:
    """Rows under the header that starts with ``first``, wherever it sits."""
    workbook = load_workbook(io.BytesIO(data), data_only=True)
    values = [list(row) for row in workbook[sheet].iter_rows(values_only=True)]
    header_index = next(i for i, row in enumerate(values) if row and row[0] == first)
    header = [str(cell) for cell in values[header_index]]
    return [
        dict(zip(header, row, strict=True))
        for row in values[header_index + 1 :]
        if row[0] is not None
    ]


def _day(value: Any) -> date:
    assert isinstance(value, datetime)
    return value.date()


def test_step_codes_match_the_step_table() -> None:
    assert tuple(code for code, _, _ in PACKAGE_STEPS) == PACKAGE_STEP_CODES


def test_workbook_sheets_and_titles() -> None:
    workbook = load_workbook(io.BytesIO(render_pd_log(sample_schedule(), DETAILS)))
    assert workbook.sheetnames == ["P&D log", "Activities", "Calendar"]
    for name in workbook.sheetnames:
        texts = [row[0] for row in workbook[name].iter_rows(max_row=4, values_only=True)]
        assert SYNTHETIC_NOTE in texts
    assert workbook["P&D log"]["A1"].value == (
        "Synthetic Project Alpha - Procurement and delivery log"
    )


def test_log_rows_match_the_schedule() -> None:
    schedule = sample_schedule()
    results = compute_cpm(schedule)
    when = dated(schedule, results)
    rows = {r["Tag"]: r for r in _rows(render_pd_log(schedule, DETAILS), "P&D log", "Tag")}
    assert set(rows) == {"SWGR-A", "XFMR-1"}
    swgr = rows["SWGR-A"]
    assert list(swgr) == list(LOG_HEADER)
    assert swgr["PO number"] == "PO-ALPHA-1001"
    assert swgr["Status"] == "Approved as noted"
    assert _day(swgr["ROS date"]) == date(2027, 6, 30)
    assert _day(swgr["Release to mfg"]) == when["SWGR-A-REL"].early_finish.date()
    assert _day(swgr["Expected on site"]) == when["SWGR-A-ROS"].early_finish.date()
    assert swgr["Lead time (working days)"] == 150
    for tag, row in rows.items():
        assert row["Float to ROS (days)"] == results[f"{tag}-ROS"].total_float_days
    assert rows["XFMR-1"]["Float to ROS (days)"] < 0
    assert rows["XFMR-1"]["Supplier"] in ("", None)


def test_activity_rows_match_the_cpm() -> None:
    schedule = sample_schedule()
    results = compute_cpm(schedule)
    when = dated(schedule, results)
    rows = _rows(render_pd_log(schedule), "Activities", "Activity ID")
    assert [r["Activity ID"] for r in rows] == [a.code for a in schedule.activities]
    assert list(rows[0]) == list(ACTIVITY_HEADER)
    for row in rows:
        code = row["Activity ID"]
        assert row["Duration (days)"] == schedule.activity(code).duration_days
        assert row["Total float (days)"] == results[code].total_float_days
        assert row["Free float (days)"] == results[code].free_float_days
        assert _day(row["Early start"]) == when[code].early_start.date()
        assert _day(row["Late finish"]) == when[code].late_finish.date()
    by_code = {r["Activity ID"]: r for r in rows}
    assert by_code["SWGR-A-ROS"]["Constraint"] == "Finish on or before"
    assert _day(by_code["SWGR-A-ROS"]["Constraint date"]) == date(2027, 6, 30)
    assert by_code["SWGR-A-MFG"]["Predecessors"] == "SWGR-A-REL FS+0"
    assert by_code["COMM"]["Predecessors"] == "SWGR-A-INS FS+0; XFMR-1-INS FS+0"


def test_calendar_sheet_lists_working_days_and_holidays() -> None:
    rows = _rows(render_pd_log(sample_schedule()), "Calendar", "Calendar")
    project = [r for r in rows if r["Calendar"] == "Project 5x8"]
    assert [_day(r["Holiday"]) for r in project] == [date(2026, 11, 26), date(2026, 12, 25)]
    assert project[0]["Working days"] == "Mon, Tue, Wed, Thu, Fri"
    factory = [r for r in rows if r["Calendar"] == "Factory 6x8"]
    assert factory[0]["Working days"].endswith("Sat")
    assert factory[0]["Holiday"] is None


def test_details_for_unknown_packages_are_rejected() -> None:
    with pytest.raises(ValueError, match="not in the schedule"):
        render_pd_log(sample_schedule(), {"GEN-9": PackageDetails()})


def test_schedule_rejects_a_package_without_its_activities() -> None:
    schedule = sample_schedule()
    with pytest.raises(ValueError, match="missing activities"):
        schedule.model_validate(
            schedule.model_dump()
            | {"activities": [a for a in schedule.activities if a.code != "SWGR-A-SHP"]}
            | {
                "relationships": [
                    r
                    for r in schedule.relationships
                    if "SWGR-A-SHP" not in (r.predecessor, r.successor)
                ]
            }
        )


def test_pd_log_is_deterministic() -> None:
    assert render_pd_log(sample_schedule(), DETAILS) == render_pd_log(sample_schedule(), DETAILS)
