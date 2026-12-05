"""Every synthetic XER: the floats it prints are the generator's, and ours agree.

The reader here is a test fixture, not the importer (RG-042): it reads just the tasks,
links, calendar and data date that the float check needs.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from releasegate_core.records import LinkType, ScheduleActivity
from releasegate_schedule.calendars import WorkCalendar
from releasegate_schedule.critical_path import critical_path

from .conftest import ROOT
from .test_critical_path import act

# --- every synthetic XER: the printed floats are the generator's ---------------------

SCHEDULES = sorted((ROOT / "data" / "synthetic").glob("*/project/*_schedule.xer"))
LINK_TYPES = {
    "PR_FS": LinkType.FS,
    "PR_SS": LinkType.SS,
    "PR_FF": LinkType.FF,
    "PR_SF": LinkType.SF,
}


def read_xer(path: Path) -> tuple[list[ScheduleActivity], WorkCalendar, date]:
    """Just enough of an XER to check floats: tasks, links, the calendar and data date."""
    tables: dict[str, list[dict[str, str]]] = {}
    table, fields = "", list[str]()
    for line in path.read_text(encoding="utf-8").splitlines():
        kind, *values = line.split("\t")
        if kind == "%T":
            table = values[0]
            tables[table] = []
        elif kind == "%F":
            fields = values
        elif kind == "%R":
            tables[table].append(dict(zip(fields, values, strict=False)))
    calendars = {c["clndr_id"]: c for c in tables["CALENDAR"]}
    tasks = tables["TASK"]
    [clndr_id] = {t["clndr_id"] for t in tasks}
    calendar = calendars[clndr_id]
    hours = int(calendar["day_hr_cnt"])
    data = calendar["clndr_data"]
    days = {int(d) for d in re.findall(r"\(0\|\|(\d)\(\)\(\(0\|\|0\(s\|", data)}
    holidays = {
        date(1899, 12, 30) + timedelta(days=int(n)) for n in re.findall(r"\(d\|(\d+)\)", data)
    }
    work = WorkCalendar(
        name=calendar["clndr_name"],
        workdays=frozenset((d - 2) % 7 for d in days),
        holidays=frozenset(holidays),
    )
    [project] = tables["PROJECT"]
    data_date = datetime.strptime(project["plan_start_date"], "%Y-%m-%d %H:%M").date()
    codes = {t["task_id"]: t["task_code"] for t in tasks}
    links: dict[str, list[tuple[str, LinkType, int]]] = {t["task_id"]: [] for t in tasks}
    for pred in tables.get("TASKPRED", []):
        lag = Decimal(pred["lag_hr_cnt"] or "0") / hours
        links[pred["task_id"]].append(
            (codes[pred["pred_task_id"]], LINK_TYPES[pred["pred_type"]], int(lag))
        )
    activities = [
        act(
            t["task_code"],
            int(Decimal(t["target_drtn_hr_cnt"]) / hours),
            *links[t["task_id"]],
            ros=datetime.strptime(t["cstr_date"], "%Y-%m-%d %H:%M").date()
            if t["cstr_type"] == "CS_MEOB"
            else None,
            printed=int(Decimal(t["total_float_hr_cnt"]) / hours),
        )
        for t in tasks
    ]
    return activities, work, data_date


@pytest.mark.parametrize("path", SCHEDULES, ids=[p.parent.parent.name for p in SCHEDULES])
def test_computed_floats_match_every_synthetic_xer(path: Path) -> None:
    activities, calendar, data_date = read_xer(path)
    result = critical_path(activities, calendar, data_date)
    assert result.computed
    assert result.issues == [], [i.detail for i in result.issues]
    assert all(a.total_float_days == a.computed_total_float_days for a in result.activities)
    assert result.critical_path  # every generated schedule ends in a critical milestone


def test_there_are_synthetic_schedules_to_check() -> None:
    assert len(SCHEDULES) >= 3


def test_alpha_swgr_a_carries_forty_two_days_of_float() -> None:
    alpha = next(p for p in SCHEDULES if p.name == "ALPHA_schedule.xer")
    result = critical_path(*read_xer(alpha))
    ros = result.activity("SWGR-A-ROS")
    assert ros is not None
    assert ros.late_finish_date == date(2027, 11, 15)
    assert ros.total_float_days == 42  # 336 hours on an eight-hour day
