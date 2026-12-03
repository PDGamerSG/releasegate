"""Primavera P6 XER export of a synthetic schedule.

XER is P6's tab-separated export: an ``ERMHDR`` line, then tables, each with a ``%T`` name
line, a ``%F`` column line and ``%R`` rows, and a closing ``%E``. The writer emits the
tables a reader needs to rebuild the network: calendars, the project and its scheduling
options, the WBS, activities and relationships. Delivery milestones carry their
required-on-site dates as "finish on or before" constraints.

Dates, float and durations come from the generator's own CPM run, so tests can check that
a reader recovers exactly the float the generator computed. Durations, lags and float are
in hours at the calendar's hours per day, as P6 stores them.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from releasegate_synth.schedule import (
    WORKDAY_FINISH,
    CpmResult,
    DatedResult,
    Schedule,
    ScheduleCalendar,
    compute_cpm,
    dated,
)

CODEC = "cp1252"
P6_VERSION = "19.12"
EXPORT_USER = "synthetic"
EXPORT_USER_NAME = "Synthetic Scheduler"
CURRENCY = "US Dollar"

PROJECT_ID = "1001"
ROOT_WBS_ID = "2001"
FIRST_WBS_ID = 2002
FIRST_TASK_ID = 3001
FIRST_PRED_ID = 4001

_EXCEL_EPOCH = date(1899, 12, 31)

CALENDAR_FIELDS = (
    "clndr_id",
    "default_flag",
    "clndr_name",
    "proj_id",
    "base_clndr_id",
    "last_chng_date",
    "clndr_type",
    "day_hr_cnt",
    "week_hr_cnt",
    "month_hr_cnt",
    "year_hr_cnt",
    "rsrc_private",
    "clndr_data",
)
PROJECT_FIELDS = (
    "proj_id",
    "proj_short_name",
    "export_flag",
    "clndr_id",
    "plan_start_date",
    "plan_end_date",
    "scd_end_date",
    "add_date",
    "last_recalc_date",
    "last_schedule_date",
    "last_fin_dates_id",
)
SCHEDOPTIONS_FIELDS = (
    "schedoptions_id",
    "proj_id",
    "sched_outer_depend_type",
    "sched_open_critical_flag",
    "sched_lag_early_start_flag",
    "sched_retained_logic",
    "sched_setplantoforecast",
    "sched_float_type",
    "sched_calendar_on_relationship_lag",
    "sched_use_expect_end_flag",
    "sched_progress_override",
    "sched_use_project_end_date_for_float",
)
PROJWBS_FIELDS = (
    "wbs_id",
    "proj_id",
    "seq_num",
    "proj_node_flag",
    "status_code",
    "wbs_short_name",
    "wbs_name",
    "parent_wbs_id",
)
TASK_FIELDS = (
    "task_id",
    "proj_id",
    "wbs_id",
    "clndr_id",
    "phys_complete_pct",
    "complete_pct_type",
    "task_type",
    "duration_type",
    "status_code",
    "task_code",
    "task_name",
    "total_float_hr_cnt",
    "free_float_hr_cnt",
    "remain_drtn_hr_cnt",
    "act_work_qty",
    "target_work_qty",
    "target_drtn_hr_cnt",
    "target_equip_qty",
    "act_equip_qty",
    "cstr_date",
    "act_start_date",
    "act_end_date",
    "late_start_date",
    "late_end_date",
    "expect_end_date",
    "early_start_date",
    "early_end_date",
    "restart_date",
    "reend_date",
    "target_start_date",
    "target_end_date",
    "rem_late_start_date",
    "rem_late_end_date",
    "cstr_type",
    "suspend_date",
    "resume_date",
    "float_path",
    "float_path_order",
    "cstr_date2",
    "cstr_type2",
    "driving_path_flag",
    "create_date",
    "update_date",
)
TASKPRED_FIELDS = (
    "task_pred_id",
    "task_id",
    "pred_task_id",
    "proj_id",
    "pred_proj_id",
    "pred_type",
    "lag_hr_cnt",
    "float_path",
    "aref",
    "arls",
)


@dataclass
class _Table:
    name: str
    fields: Sequence[str]
    rows: list[dict[str, str]] = field(default_factory=list[dict[str, str]])

    def lines(self) -> list[str]:
        out = [f"%T\t{self.name}", "%F\t" + "\t".join(self.fields)]
        for row in self.rows:
            unknown = set(row) - set(self.fields)
            if unknown:
                raise ValueError(f"{self.name} has no columns {sorted(unknown)}")
            out.append("%R\t" + "\t".join(_clean(row.get(name, "")) for name in self.fields))
        return out


def _clean(value: str) -> str:
    return " ".join(value.replace("\t", " ").splitlines())


def stamp(moment: datetime) -> str:
    return f"{moment:%Y-%m-%d %H:%M}"


def excel_serial(day: date) -> int:
    """Excel's day number for ``day``, as P6 writes calendar exceptions (after 1900-03-01)."""
    return (day - _EXCEL_EPOCH).days + 1


def _p6_weekday(python_weekday: int) -> int:
    """P6 numbers days from Sunday as 1; Python numbers them from Monday as 0."""
    return (python_weekday + 1) % 7 + 1


def calendar_data(calendar: ScheduleCalendar) -> str:
    """The ``clndr_data`` blob: weekly shifts and non-working exceptions."""
    if calendar.hours_per_day % 2:
        raise ValueError("hours per day must split into two equal shifts")
    half = calendar.hours_per_day // 2
    morning = (8, 8 + half)
    afternoon = (morning[1] + 1, morning[1] + 1 + half)
    if afternoon[1] > 24:
        raise ValueError("shifts run past midnight")
    shifts = (
        f"(0||0(s|{morning[0]:02d}:00|f|{morning[1]:02d}:00)())"
        f"(0||1(s|{afternoon[0]:02d}:00|f|{afternoon[1]:02d}:00)())"
    )
    working = {_p6_weekday(day) for day in calendar.workdays}
    days = "".join(
        f"(0||{n}()({shifts}))" if n in working else f"(0||{n}()())" for n in range(1, 8)
    )
    exceptions = "".join(
        f"(0||{i}(d|{excel_serial(day)})())" for i, day in enumerate(sorted(calendar.holidays))
    )
    return (
        "(0||CalendarData()("
        f"(0||DaysOfWeek()({days}))"
        "(0||VIEW(ShowTotal|Y)())"
        f"(0||Exceptions()({exceptions}))))"
    )


def _calendar_row(
    calendar: ScheduleCalendar, *, default: bool, changed: datetime
) -> dict[str, str]:
    week = calendar.hours_per_day * len(calendar.workdays)
    return {
        "clndr_id": calendar.id,
        "default_flag": "Y" if default else "N",
        "clndr_name": calendar.name,
        "proj_id": "",
        "base_clndr_id": "",
        "last_chng_date": stamp(changed),
        "clndr_type": "CA_Base",
        "day_hr_cnt": str(calendar.hours_per_day),
        "week_hr_cnt": str(week),
        "month_hr_cnt": str(round(week * 52 / 12)),
        "year_hr_cnt": str(week * 52),
        "rsrc_private": "N",
        "clndr_data": calendar_data(calendar),
    }


def _hours(days: int, calendar: ScheduleCalendar) -> str:
    return str(days * calendar.hours_per_day)


def _task_row(
    task_id: str,
    wbs_id: str,
    schedule: Schedule,
    code: str,
    when: DatedResult,
    critical_path: set[str],
) -> dict[str, str]:
    activity = schedule.activity(code)
    calendar = schedule.calendar
    result: CpmResult = when.result
    duration = _hours(activity.duration_days, calendar)
    created = stamp(datetime.combine(schedule.data_date, WORKDAY_FINISH))
    row = {
        "task_id": task_id,
        "proj_id": PROJECT_ID,
        "wbs_id": wbs_id,
        "clndr_id": calendar.id,
        "phys_complete_pct": "0",
        "complete_pct_type": "CP_Drtn",
        "task_type": "TT_FinMile" if activity.is_milestone else "TT_Task",
        "duration_type": "DT_FixedDrtn",
        "status_code": "TK_NotStart",
        "task_code": activity.code,
        "task_name": activity.name,
        "total_float_hr_cnt": _hours(result.total_float_days, calendar),
        "free_float_hr_cnt": _hours(result.free_float_days, calendar),
        "remain_drtn_hr_cnt": duration,
        "act_work_qty": "0",
        "target_work_qty": "0",
        "target_drtn_hr_cnt": duration,
        "target_equip_qty": "0",
        "act_equip_qty": "0",
        "late_start_date": stamp(when.late_start),
        "late_end_date": stamp(when.late_finish),
        "early_start_date": stamp(when.early_start),
        "early_end_date": stamp(when.early_finish),
        "restart_date": stamp(when.early_start),
        "reend_date": stamp(when.early_finish),
        "target_start_date": stamp(when.early_start),
        "target_end_date": stamp(when.early_finish),
        "rem_late_start_date": stamp(when.late_start),
        "rem_late_end_date": stamp(when.late_finish),
        "driving_path_flag": "Y" if code in critical_path else "N",
        "create_date": created,
        "update_date": created,
    }
    if activity.ros_date is not None:
        row["cstr_type"] = "CS_MEOB"
        row["cstr_date"] = stamp(datetime.combine(activity.ros_date, WORKDAY_FINISH))
    return row


def _critical_path(schedule: Schedule, results: dict[str, CpmResult]) -> set[str]:
    lowest = min(r.total_float_days for r in results.values())
    return {code for code, r in results.items() if r.total_float_days == lowest}


def xer_tables(schedule: Schedule) -> list[_Table]:
    results = compute_cpm(schedule)
    when = dated(schedule, results)
    changed = datetime.combine(schedule.data_date, WORKDAY_FINISH)
    data_moment = datetime.combine(schedule.data_date, WORKDAY_FINISH.replace(hour=8))
    finish = max(w.early_finish for w in when.values())

    calendars = _Table("CALENDAR", CALENDAR_FIELDS)
    calendars.rows.append(_calendar_row(schedule.calendar, default=True, changed=changed))
    for other in schedule.other_calendars:
        calendars.rows.append(_calendar_row(other, default=False, changed=changed))

    project = _Table("PROJECT", PROJECT_FIELDS)
    project.rows.append(
        {
            "proj_id": PROJECT_ID,
            "proj_short_name": schedule.project_code,
            "export_flag": "Y",
            "clndr_id": schedule.calendar.id,
            "plan_start_date": stamp(data_moment),
            "plan_end_date": "",
            "scd_end_date": stamp(finish),
            "add_date": stamp(data_moment),
            "last_recalc_date": stamp(data_moment),
            "last_schedule_date": stamp(data_moment),
        }
    )
    options = _Table("SCHEDOPTIONS", SCHEDOPTIONS_FIELDS)
    options.rows.append(
        {
            "schedoptions_id": "1",
            "proj_id": PROJECT_ID,
            "sched_outer_depend_type": "SD_Both",
            "sched_open_critical_flag": "N",
            "sched_lag_early_start_flag": "Y",
            "sched_retained_logic": "Y",
            "sched_setplantoforecast": "N",
            "sched_float_type": "FT_FF",
            "sched_calendar_on_relationship_lag": "rcal_Successor",
            "sched_use_expect_end_flag": "Y",
            "sched_progress_override": "N",
            "sched_use_project_end_date_for_float": "N",
        }
    )

    wbs = _Table("PROJWBS", PROJWBS_FIELDS)
    wbs.rows.append(
        {
            "wbs_id": ROOT_WBS_ID,
            "proj_id": PROJECT_ID,
            "seq_num": "0",
            "proj_node_flag": "Y",
            "status_code": "WS_Open",
            "wbs_short_name": schedule.project_code,
            "wbs_name": schedule.project_name,
            "parent_wbs_id": "",
        }
    )
    wbs_ids: dict[str, str] = {}
    for activity in schedule.activities:
        if activity.wbs not in wbs_ids:
            wbs_id = str(FIRST_WBS_ID + len(wbs_ids))
            wbs_ids[activity.wbs] = wbs_id
            wbs.rows.append(
                {
                    "wbs_id": wbs_id,
                    "proj_id": PROJECT_ID,
                    "seq_num": str(len(wbs_ids)),
                    "proj_node_flag": "N",
                    "status_code": "WS_Open",
                    "wbs_short_name": activity.wbs.upper().replace(" ", "-")[:20],
                    "wbs_name": activity.wbs,
                    "parent_wbs_id": ROOT_WBS_ID,
                }
            )

    critical = _critical_path(schedule, results)
    task_ids = {a.code: str(FIRST_TASK_ID + i) for i, a in enumerate(schedule.activities)}
    tasks = _Table("TASK", TASK_FIELDS)
    for activity in schedule.activities:
        tasks.rows.append(
            _task_row(
                task_ids[activity.code],
                wbs_ids[activity.wbs],
                schedule,
                activity.code,
                when[activity.code],
                critical,
            )
        )

    preds = _Table("TASKPRED", TASKPRED_FIELDS)
    for i, rel in enumerate(schedule.relationships):
        preds.rows.append(
            {
                "task_pred_id": str(FIRST_PRED_ID + i),
                "task_id": task_ids[rel.successor],
                "pred_task_id": task_ids[rel.predecessor],
                "proj_id": PROJECT_ID,
                "pred_proj_id": PROJECT_ID,
                "pred_type": f"PR_{rel.kind}",
                "lag_hr_cnt": _hours(rel.lag_days, schedule.calendar),
            }
        )
    return [calendars, project, options, wbs, tasks, preds]


def render_xer(schedule: Schedule) -> bytes:
    """The schedule as a P6 XER file, encoded as P6 writes it."""
    header = "\t".join(
        (
            "ERMHDR",
            P6_VERSION,
            schedule.data_date.isoformat(),
            "Project",
            EXPORT_USER,
            EXPORT_USER_NAME,
            "dbxDatabaseNoName",
            "Project Management",
            CURRENCY,
        )
    )
    lines = [header]
    for table in xer_tables(schedule):
        lines.extend(table.lines())
    lines.append("%E")
    return ("\r\n".join(lines) + "\r\n").encode(CODEC)
