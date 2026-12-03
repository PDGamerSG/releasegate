from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime

from releasegate_synth.documents.msp import (
    ACTIVITY_ID_ALIAS,
    NAMESPACE,
    TEXT1_FIELD_ID,
    render_msp_xml,
)
from releasegate_synth.schedule import ScheduleCalendar, compute_cpm, dated

from .conftest import sample_schedule

NS = {"p": NAMESPACE}
TENTHS_PER_DAY = 8 * 60 * 10


def _root() -> ET.Element:
    return ET.fromstring(render_msp_xml(sample_schedule()))


def _text(node: ET.Element, tag: str) -> str:
    found = node.find(f"p:{tag}", NS)
    assert found is not None, tag
    return found.text or ""


def _tasks_by_code(root: ET.Element) -> dict[str, ET.Element]:
    tasks: dict[str, ET.Element] = {}
    for task in root.iterfind("p:Tasks/p:Task", NS):
        value = task.find("p:ExtendedAttribute/p:Value", NS)
        if value is not None and value.text:
            tasks[value.text] = task
    return tasks


def _when(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S")


def test_project_header() -> None:
    root = _root()
    assert root.tag == f"{{{NAMESPACE}}}Project"
    assert _text(root, "Title") == "Synthetic Project Alpha"
    assert _text(root, "StartDate") == "2026-09-07T08:00:00"
    assert _text(root, "MinutesPerDay") == "480"
    alias = root.find("p:ExtendedAttributes/p:ExtendedAttribute", NS)
    assert alias is not None
    assert _text(alias, "FieldID") == TEXT1_FIELD_ID
    assert _text(alias, "Alias") == ACTIVITY_ID_ALIAS


def test_slack_matches_the_generator_cpm() -> None:
    schedule = sample_schedule()
    results = compute_cpm(schedule)
    tasks = _tasks_by_code(_root())
    assert set(tasks) == {a.code for a in schedule.activities}
    for code, result in results.items():
        task = tasks[code]
        assert int(_text(task, "TotalSlack")) / TENTHS_PER_DAY == result.total_float_days
        assert int(_text(task, "FreeSlack")) / TENTHS_PER_DAY == result.free_float_days
        assert _text(task, "Critical") == str(int(result.total_float_days <= 0))


def test_dates_and_durations_match_the_generator() -> None:
    schedule = sample_schedule()
    when = dated(schedule, compute_cpm(schedule))
    for code, task in _tasks_by_code(_root()).items():
        expected = when[code]
        assert _when(_text(task, "EarlyStart")) == expected.early_start
        assert _when(_text(task, "EarlyFinish")) == expected.early_finish
        assert _when(_text(task, "LateStart")) == expected.late_start
        assert _when(_text(task, "LateFinish")) == expected.late_finish
        days = schedule.activity(code).duration_days
        assert _text(task, "Duration") == f"PT{days * 8}H0M0S"
        assert _text(task, "Milestone") == str(int(days == 0))


def test_ros_dates_become_finish_no_later_than_constraints() -> None:
    tasks = _tasks_by_code(_root())
    assert _text(tasks["SWGR-A-ROS"], "ConstraintType") == "7"
    assert _text(tasks["SWGR-A-ROS"], "ConstraintDate") == "2027-06-30T17:00:00"
    assert _text(tasks["SWGR-A-MFG"], "ConstraintType") == "0"


def test_predecessor_links_point_at_task_uids() -> None:
    schedule = sample_schedule()
    root = _root()
    tasks = _tasks_by_code(root)
    code_by_uid = {_text(task, "UID"): code for code, task in tasks.items()}
    links: set[tuple[str, str]] = set()
    for code, task in tasks.items():
        for link in task.iterfind("p:PredecessorLink", NS):
            assert _text(link, "Type") == "1"
            assert _text(link, "LinkLag") == "0"
            links.add((code_by_uid[_text(link, "PredecessorUID")], code))
    assert links == {(r.predecessor, r.successor) for r in schedule.relationships}


def test_wbs_groups_are_summary_tasks() -> None:
    root = _root()
    summaries = [
        _text(t, "Name") for t in root.iterfind("p:Tasks/p:Task", NS) if _text(t, "Summary") == "1"
    ]
    assert summaries == ["Procurement", "Construction"]


def test_calendar_weekdays_and_exceptions() -> None:
    root = _root()
    calendars = {_text(c, "Name"): c for c in root.iterfind("p:Calendars/p:Calendar", NS)}
    project = calendars["Project 5x8"]
    days = {_text(d, "DayType"): d for d in project.iterfind("p:WeekDays/p:WeekDay", NS)}
    assert _text(days["1"], "DayWorking") == "0"
    assert _text(days["2"], "DayWorking") == "1"
    times = [
        (_text(w, "FromTime"), _text(w, "ToTime"))
        for w in days["2"].iterfind("p:WorkingTimes/p:WorkingTime", NS)
    ]
    assert times == [("08:00:00", "12:00:00"), ("13:00:00", "17:00:00")]
    holidays = [
        _text(d, "TimePeriod/p:FromDate")
        for d in project.iterfind("p:WeekDays/p:WeekDay", NS)
        if _text(d, "DayType") == "0"
    ]
    assert holidays == ["2026-11-26T00:00:00", "2026-12-25T00:00:00"]
    factory_saturday = next(
        d
        for d in calendars["Factory 6x8"].iterfind("p:WeekDays/p:WeekDay", NS)
        if _text(d, "DayType") == "7"
    )
    assert _text(factory_saturday, "DayWorking") == "1"


def test_ten_hour_days_change_shifts_and_finish_time() -> None:
    calendar = ScheduleCalendar(id="9", name="Long days", hours_per_day=10)
    assert calendar.shifts[1][1].hour == 19
    assert calendar.finish_time.hour == 19


def test_msp_xml_is_deterministic() -> None:
    assert render_msp_xml(sample_schedule()) == render_msp_xml(sample_schedule())
