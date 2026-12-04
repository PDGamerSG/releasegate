"""Microsoft Project XML (MSPDI) export of a synthetic schedule.

Many contractors keep the master schedule in Microsoft Project rather than P6, and share
it as the XML interchange format. The writer emits one base calendar with its exceptions,
a summary task per WBS group, and the activities with their CPM dates, slack and
finish-to-start links. Required-on-site dates become "finish no later than" constraints.

MSPDI stores durations as ISO 8601 periods, and slack and lag in tenths of a minute. The
activity code goes into the Text1 field, aliased "Activity ID", so a reader can match the
XER and XML exports of the same schedule.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime

from releasegate_synth.schedule import (
    WORKDAY_START,
    DatedResult,
    Schedule,
    ScheduleCalendar,
    compute_cpm,
    dated,
)

NAMESPACE = "http://schemas.microsoft.com/project"
TEXT1_FIELD_ID = "188743731"
ACTIVITY_ID_ALIAS = "Activity ID"
CONSTRAINT_ASAP = "0"
CONSTRAINT_FNLT = "7"
LINK_FS = "1"
FORMAT_DAYS = "7"
FIXED_DURATION = "1"

_LINK_TYPES = {"FS": LINK_FS}


def _iso(moment: datetime) -> str:
    return f"{moment:%Y-%m-%dT%H:%M:%S}"


def _duration(days: int, calendar: ScheduleCalendar) -> str:
    return f"PT{days * calendar.hours_per_day}H0M0S"


def tenths_of_minutes(days: int, calendar: ScheduleCalendar) -> int:
    return days * calendar.hours_per_day * 60 * 10


def _add(parent: ET.Element, tag: str, text: str | int) -> ET.Element:
    child = ET.SubElement(parent, tag)
    child.text = str(text)
    return child


def _calendar(parent: ET.Element, calendar: ScheduleCalendar) -> None:
    node = ET.SubElement(parent, "Calendar")
    _add(node, "UID", calendar.id)
    _add(node, "Name", calendar.name)
    _add(node, "IsBaseCalendar", 1)
    _add(node, "BaseCalendarUID", -1)
    days = ET.SubElement(node, "WeekDays")
    for day_type in range(1, 8):
        python_weekday = (day_type + 5) % 7
        working = python_weekday in calendar.workdays
        day = ET.SubElement(days, "WeekDay")
        _add(day, "DayType", day_type)
        _add(day, "DayWorking", int(working))
        if working:
            times = ET.SubElement(day, "WorkingTimes")
            for start, finish in calendar.shifts:
                period = ET.SubElement(times, "WorkingTime")
                _add(period, "FromTime", f"{start:%H:%M:%S}")
                _add(period, "ToTime", f"{finish:%H:%M:%S}")
    for holiday in sorted(calendar.holidays):
        day = ET.SubElement(days, "WeekDay")
        _add(day, "DayType", 0)
        _add(day, "DayWorking", 0)
        span = ET.SubElement(day, "TimePeriod")
        _add(span, "FromDate", f"{holiday:%Y-%m-%d}T00:00:00")
        _add(span, "ToDate", f"{holiday:%Y-%m-%d}T23:59:00")


def _summary(
    parent: ET.Element, uid: int, outline: int, name: str, children: list[DatedResult]
) -> None:
    task = ET.SubElement(parent, "Task")
    _add(task, "UID", uid)
    _add(task, "ID", uid)
    _add(task, "Name", name)
    _add(task, "Type", FIXED_DURATION)
    _add(task, "WBS", outline)
    _add(task, "OutlineNumber", outline)
    _add(task, "OutlineLevel", 1)
    _add(task, "Start", _iso(min(c.early_start for c in children)))
    _add(task, "Finish", _iso(max(c.early_finish for c in children)))
    _add(task, "Summary", 1)
    _add(task, "Milestone", 0)


def render_msp_xml(schedule: Schedule) -> bytes:
    """The schedule as Microsoft Project XML, UTF-8 encoded."""
    calendar = schedule.calendar
    results = compute_cpm(schedule)
    when = dated(schedule, results)
    start = datetime.combine(schedule.data_date, WORKDAY_START)
    finish = max(w.early_finish for w in when.values())

    root = ET.Element("Project", {"xmlns": NAMESPACE})
    _add(root, "SaveVersion", 14)
    _add(root, "Name", f"{schedule.project_code}.xml")
    _add(root, "Title", schedule.project_name)
    _add(root, "ScheduleFromStart", 1)
    _add(root, "StartDate", _iso(start))
    _add(root, "FinishDate", _iso(finish))
    _add(root, "CalendarUID", calendar.id)
    _add(root, "DefaultStartTime", f"{WORKDAY_START:%H:%M:%S}")
    _add(root, "DefaultFinishTime", f"{calendar.finish_time:%H:%M:%S}")
    _add(root, "MinutesPerDay", calendar.hours_per_day * 60)
    _add(root, "MinutesPerWeek", calendar.hours_per_day * 60 * len(calendar.workdays))
    _add(root, "DaysPerMonth", 20)
    _add(root, "CurrentDate", _iso(start))
    _add(root, "StatusDate", _iso(start))

    attributes = ET.SubElement(root, "ExtendedAttributes")
    attribute = ET.SubElement(attributes, "ExtendedAttribute")
    _add(attribute, "FieldID", TEXT1_FIELD_ID)
    _add(attribute, "FieldName", "Text1")
    _add(attribute, "Alias", ACTIVITY_ID_ALIAS)

    calendars = ET.SubElement(root, "Calendars")
    _calendar(calendars, calendar)
    for other in schedule.other_calendars:
        _calendar(calendars, other)

    groups: dict[str, list[str]] = {}
    for activity in schedule.activities:
        groups.setdefault(activity.wbs, []).append(activity.code)

    uids: dict[str, int] = {}
    uid = 0
    for codes in groups.values():
        uid += 1
        for code in codes:
            uid += 1
            uids[code] = uid

    preds: dict[str, list[tuple[str, str, int]]] = {a.code: [] for a in schedule.activities}
    for rel in schedule.relationships:
        preds[rel.successor].append((rel.predecessor, _LINK_TYPES[rel.kind], rel.lag_days))

    tasks = ET.SubElement(root, "Tasks")
    uid = 0
    for group, (name, codes) in enumerate(groups.items(), start=1):
        uid += 1
        _summary(tasks, uid, group, name, [when[c] for c in codes])
        for position, code in enumerate(codes, start=1):
            uid += 1
            activity = schedule.activity(code)
            result = results[code]
            moments = when[code]
            task = ET.SubElement(tasks, "Task")
            _add(task, "UID", uid)
            _add(task, "ID", uid)
            _add(task, "Name", activity.name)
            _add(task, "Type", FIXED_DURATION)
            _add(task, "WBS", f"{group}.{position}")
            _add(task, "OutlineNumber", f"{group}.{position}")
            _add(task, "OutlineLevel", 2)
            _add(task, "Start", _iso(moments.early_start))
            _add(task, "Finish", _iso(moments.early_finish))
            _add(task, "Duration", _duration(activity.duration_days, calendar))
            _add(task, "DurationFormat", FORMAT_DAYS)
            _add(task, "Milestone", int(activity.is_milestone))
            _add(task, "Summary", 0)
            _add(task, "Critical", int(result.critical))
            _add(task, "EarlyStart", _iso(moments.early_start))
            _add(task, "EarlyFinish", _iso(moments.early_finish))
            _add(task, "LateStart", _iso(moments.late_start))
            _add(task, "LateFinish", _iso(moments.late_finish))
            _add(task, "FreeSlack", tenths_of_minutes(result.free_float_days, calendar))
            _add(task, "TotalSlack", tenths_of_minutes(result.total_float_days, calendar))
            if activity.ros_date is not None:
                _add(task, "ConstraintType", CONSTRAINT_FNLT)
                _add(
                    task,
                    "ConstraintDate",
                    _iso(datetime.combine(activity.ros_date, calendar.finish_time)),
                )
            else:
                _add(task, "ConstraintType", CONSTRAINT_ASAP)
            _add(task, "CalendarUID", -1)
            for predecessor, link_type, lag in preds[code]:
                link = ET.SubElement(task, "PredecessorLink")
                _add(link, "PredecessorUID", uids[predecessor])
                _add(link, "Type", link_type)
                _add(link, "LinkLag", tenths_of_minutes(lag, calendar))
                _add(link, "LagFormat", FORMAT_DAYS)
            extended = ET.SubElement(task, "ExtendedAttribute")
            _add(extended, "FieldID", TEXT1_FIELD_ID)
            _add(extended, "Value", code)

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
