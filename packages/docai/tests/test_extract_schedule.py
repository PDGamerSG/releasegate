"""Schedule importers: P6 XER and Microsoft Project XML give the same cited activities."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

import pytest

from releasegate_core.records import LinkType, ScheduleActivity
from releasegate_docai.extract.schedule import read_schedule
from releasegate_docai.extract.schedule.msp import duration_minutes

ROOT = Path(__file__).resolve().parents[3]
XER_FILES = sorted(
    p
    for p in (ROOT / "data" / "synthetic").glob("*/project/*_schedule.xer")
    if p.parent.parent.name != "ZETA"  # the held-out project is not read by tests
)


def _read(data: bytes, name: str = "schedule.xer") -> tuple[list[ScheduleActivity], list[str]]:
    result = read_schedule(
        data, doc_id="doc_schedule", sha256=hashlib.sha256(data).hexdigest(), file_name=name
    )
    return result.activities, [f"{i.reason}: {i.detail}" for i in result.issues]


def _shape(activity: ScheduleActivity) -> tuple[object, ...]:
    return (
        activity.activity_code,
        activity.name.value,
        activity.package_tag.value if activity.package_tag else None,
        activity.duration_days,
        activity.start_date.value if activity.start_date else None,
        activity.finish_date.value if activity.finish_date else None,
        activity.ros_date.value if activity.ros_date else None,
        activity.total_float_days.value if activity.total_float_days else None,
        activity.critical,
        activity.calendar,
        tuple((k.predecessor, k.link_type, k.lag_days) for k in activity.predecessors),
    )


def test_there_are_synthetic_schedules_in_both_formats() -> None:
    assert len(XER_FILES) >= 3
    assert all(p.with_suffix(".xml").is_file() for p in XER_FILES)


@pytest.mark.parametrize("xer", XER_FILES, ids=[p.parent.parent.name for p in XER_FILES])
def test_both_formats_of_every_synthetic_schedule_agree(xer: Path) -> None:
    from_xer, xer_issues = _read(xer.read_bytes(), xer.name)
    from_xml, xml_issues = _read(xer.with_suffix(".xml").read_bytes(), xer.with_suffix(".xml").name)
    assert xer_issues == []
    assert xml_issues == []
    assert from_xer
    assert sorted(map(_shape, from_xer), key=str) == sorted(map(_shape, from_xml), key=str)


@pytest.mark.parametrize("xer", XER_FILES, ids=[p.parent.parent.name for p in XER_FILES])
def test_every_value_quotes_the_field_it_was_read_from(xer: Path) -> None:
    text = xer.read_text(encoding="utf-8").splitlines()
    activities, _ = _read(xer.read_bytes(), xer.name)
    for activity in activities:
        for grounded in (activity.name, activity.ros_date, activity.total_float_days):
            if grounded is None:
                continue
            evidence = grounded.evidence
            assert evidence.row is not None
            assert evidence.sheet == "TASK"
            assert evidence.quote in text[evidence.row - 1].split("\t")


def test_alpha_swgr_a_delivery_milestone() -> None:
    xer = next(p for p in XER_FILES if p.name == "ALPHA_schedule.xer")
    activities, _ = _read(xer.read_bytes())
    ros = next(a for a in activities if a.activity_code == "SWGR-A-ROS")
    assert ros.ros_date is not None
    assert ros.ros_date.value == date(2027, 11, 15)
    assert ros.ros_date.evidence.quote == "2027-11-15 17:00"
    assert ros.total_float_days is not None
    assert ros.total_float_days.value == 42  # 336 hours on an eight-hour day
    assert ros.total_float_days.evidence.quote == "336"
    assert ros.critical is False
    assert ros.package_tag is not None
    assert ros.package_tag.value == "SWGR-A"
    links = [(k.predecessor, k.link_type) for k in ros.predecessors]
    assert links == [("SWGR-A-SHP", LinkType.FS)]
    # Only delivery milestones carry a required-on-site date.
    assert all(a.ros_date is None for a in activities if not a.activity_code.endswith("-ROS"))


XER_TEMPLATE = (
    "ERMHDR\t19.12\t2026-12-07\n"
    "%T\tCALENDAR\n%F\tclndr_id\tclndr_name\tday_hr_cnt\n%R\t1\tSite\t8\n"
    "%T\tTASK\n"
    "%F\ttask_id\tclndr_id\ttask_type\ttask_code\ttask_name\ttarget_drtn_hr_cnt"
    "\ttotal_float_hr_cnt\tcstr_type\tcstr_date\tearly_start_date\tearly_end_date\n"
    "%R\t1\t1\tTT_Task\tPKG-1-MFG\tPKG-1 Pump: Manufacture\t{hours}\t0\t\t\t"
    "2027-01-04 08:00\t2027-01-08 17:00\n"
    "%R\t2\t1\tTT_FinMile\tPKG-1-ROS\tPKG-1 Pump: Delivered to site\t0\t0\tCS_MEOB"
    "\t2027-02-01 17:00\t2027-01-08 17:00\t2027-01-08 17:00\n"
    "%T\tTASKPRED\n%F\ttask_id\tpred_task_id\tpred_type\tlag_hr_cnt\n%R\t2\t1\tPR_FS\t{lag}\n"
    "%E\n"
)


def test_a_conversion_that_is_not_whole_days_is_left_out_with_an_issue() -> None:
    data = XER_TEMPLATE.format(hours="28", lag="0").encode()
    activities, issues = _read(data)
    manufacture = next(a for a in activities if a.activity_code == "PKG-1-MFG")
    assert manufacture.duration_days is None
    assert any(i.startswith("inexact") and "28 hours" in i for i in issues)


def test_a_lag_that_is_not_whole_days_drops_the_link_with_an_issue() -> None:
    data = XER_TEMPLATE.format(hours="40", lag="4").encode()
    activities, issues = _read(data)
    ros = next(a for a in activities if a.activity_code == "PKG-1-ROS")
    assert ros.predecessors == []
    assert ros.ros_date is not None
    assert ros.ros_date.value == date(2027, 2, 1)
    assert any("lag of 4 hours" in i for i in issues)


def test_a_row_before_its_columns_is_unreadable() -> None:
    _, issues = _read(b"ERMHDR\t19.12\n%T\tTASK\n%R\t1\tX\n%E\n")
    assert issues
    assert issues[0].startswith("unreadable")


def test_a_file_that_is_no_schedule_is_reported() -> None:
    activities, issues = _read(b"%PDF-1.7 not a schedule", "notes.pdf")
    assert activities == []
    assert issues[0].startswith("unsupported_format")


def test_an_xml_entity_expansion_is_refused() -> None:
    bomb = (
        b'<?xml version="1.0"?><!DOCTYPE p [<!ENTITY a "aaaaaaaaaa">'
        b'<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]>'
        b'<Project xmlns="http://schemas.microsoft.com/project"><Name>&b;</Name></Project>'
    )
    activities, issues = _read(bomb, "bomb.xml")
    assert activities == []
    assert issues[0].startswith("unreadable")


def test_mspdi_durations_convert_to_minutes() -> None:
    assert duration_minutes("PT80H0M0S") == 4800
    assert duration_minutes("PT1H30M0S") == 90
    assert duration_minutes("P1D") is None
