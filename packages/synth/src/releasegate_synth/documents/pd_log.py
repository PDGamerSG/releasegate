"""Procurement and delivery (P&D) log workbooks.

Smaller contractors track long-lead items in a spreadsheet rather than a scheduling tool.
The log here has three sheets:

* **P&D log**: one row per package, with the procurement milestones, the required-on-site
  (ROS) date, the expected delivery and the float against ROS. Supplier, PO and submittal
  details come from the caller, since they belong to the wider synthetic project.
* **Activities**: one row per schedule activity with CPM dates, float and predecessors,
  so an importer can rebuild the same activity records as from the XER or XML export.
* **Calendar**: the working week, hours per day and holidays.

As in real logs, each sheet has title rows above the header, so a reader must find the
header row rather than assume it is row 1. Dates are real Excel dates.
"""

from __future__ import annotations

import io
from collections.abc import Mapping, Sequence
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from pydantic import BaseModel, ConfigDict

from releasegate_synth.documents.office import normalize_zip
from releasegate_synth.schedule import (
    WORKDAY_START,
    CpmResult,
    DatedResult,
    Schedule,
    compute_cpm,
    dated,
)

SYNTHETIC_NOTE = "SYNTHETIC DATA generated for ReleaseGate evaluation. All names are fictional."
DATE_FORMAT = "yyyy-mm-dd"
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

LOG_HEADER = (
    "Tag",
    "Description",
    "Spec section",
    "Supplier",
    "PO number",
    "Submittal no.",
    "Status",
    "Submittal due",
    "Review complete",
    "Release to mfg",
    "Lead time (working days)",
    "Ship date",
    "Expected on site",
    "ROS date",
    "Float to ROS (days)",
    "Comments",
)
ACTIVITY_HEADER = (
    "Activity ID",
    "Activity name",
    "WBS",
    "Package",
    "Duration (days)",
    "Early start",
    "Early finish",
    "Late start",
    "Late finish",
    "Total float (days)",
    "Free float (days)",
    "Constraint",
    "Constraint date",
    "Predecessors",
)
CALENDAR_HEADER = ("Calendar", "Working days", "Hours per day", "Holiday")


class PackageDetails(BaseModel):
    """What the log says about a package beyond its schedule dates."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    spec_section: str = ""
    supplier: str = ""
    po_number: str = ""
    submittal_number: str = ""
    status: str = ""
    comments: str = ""


def _title(sheet: Worksheet, lines: Sequence[str]) -> None:
    for line in lines:
        sheet.append([line])
    sheet.cell(row=1, column=1).font = Font(bold=True, size=13)
    sheet.cell(row=sheet.max_row, column=1).font = Font(italic=True, size=8)
    sheet.append([])


def _header(sheet: Worksheet, header: Sequence[str], widths: Sequence[int]) -> int:
    sheet.append(list(header))
    row = sheet.max_row
    for cell in sheet[row]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDDDDD")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for column, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = f"A{row + 1}"
    return row


def _dates(sheet: Worksheet, columns: Sequence[int]) -> None:
    row = sheet.max_row
    for column in columns:
        sheet.cell(row=row, column=column).number_format = DATE_FORMAT


def _day(moment: datetime) -> date:
    return moment.date()


def _log_sheet(
    sheet: Worksheet,
    schedule: Schedule,
    when: Mapping[str, DatedResult],
    results: Mapping[str, CpmResult],
    details: Mapping[str, PackageDetails],
) -> None:
    _title(
        sheet,
        (
            f"{schedule.project_name} - Procurement and delivery log",
            f"Project {schedule.project_code}. Data date {schedule.data_date.isoformat()}.",
            SYNTHETIC_NOTE,
        ),
    )
    _header(sheet, LOG_HEADER, (10, 28, 12, 24, 16, 16, 18, 13, 13, 13, 11, 13, 13, 13, 10, 30))
    for plan in schedule.packages:
        extra = details.get(plan.tag, PackageDetails())
        code = plan.tag
        sheet.append(
            [
                plan.tag,
                plan.description,
                extra.spec_section,
                extra.supplier,
                extra.po_number,
                extra.submittal_number,
                extra.status,
                _day(when[f"{code}-SUB"].early_finish),
                _day(when[f"{code}-REV"].early_finish),
                _day(when[f"{code}-REL"].early_finish),
                plan.lead_time_days,
                _day(when[f"{code}-SHP"].early_start),
                _day(when[f"{code}-ROS"].early_finish),
                plan.ros_date,
                results[f"{code}-ROS"].total_float_days,
                extra.comments,
            ]
        )
        _dates(sheet, (8, 9, 10, 12, 13, 14))


def _activity_sheet(
    sheet: Worksheet,
    schedule: Schedule,
    when: Mapping[str, DatedResult],
    results: Mapping[str, CpmResult],
) -> None:
    _title(
        sheet,
        (
            f"{schedule.project_name} - Schedule activities",
            f"Dates and float from the schedule run of {schedule.data_date.isoformat()}.",
            SYNTHETIC_NOTE,
        ),
    )
    _header(sheet, ACTIVITY_HEADER, (16, 46, 14, 10, 9, 12, 12, 12, 12, 9, 9, 22, 13, 30))
    preds: dict[str, list[str]] = {a.code: [] for a in schedule.activities}
    for rel in schedule.relationships:
        lag = f"+{rel.lag_days}" if rel.lag_days >= 0 else str(rel.lag_days)
        preds[rel.successor].append(f"{rel.predecessor} {rel.kind}{lag}")
    for activity in schedule.activities:
        moments = when[activity.code]
        result = results[activity.code]
        constrained = activity.ros_date is not None
        sheet.append(
            [
                activity.code,
                activity.name,
                activity.wbs,
                activity.package_tag or "",
                activity.duration_days,
                _day(moments.early_start),
                _day(moments.early_finish),
                _day(moments.late_start),
                _day(moments.late_finish),
                result.total_float_days,
                result.free_float_days,
                "Finish on or before" if constrained else "",
                activity.ros_date if constrained else None,
                "; ".join(preds[activity.code]),
            ]
        )
        _dates(sheet, (6, 7, 8, 9, 13))


def _calendar_sheet(sheet: Worksheet, schedule: Schedule) -> None:
    _title(sheet, ("Working calendars", SYNTHETIC_NOTE))
    _header(sheet, CALENDAR_HEADER, (20, 30, 13, 13))
    for calendar in (schedule.calendar, *schedule.other_calendars):
        days = ", ".join(DAY_NAMES[d] for d in sorted(calendar.workdays))
        holidays = sorted(calendar.holidays) or [None]
        for holiday in holidays:
            sheet.append([calendar.name, days, calendar.hours_per_day, holiday])
            _dates(sheet, (4,))


def render_pd_log(schedule: Schedule, details: Mapping[str, PackageDetails] | None = None) -> bytes:
    """The schedule's P&D log as an xlsx workbook. Same inputs, same bytes."""
    unknown = set(details or {}) - {p.tag for p in schedule.packages}
    if unknown:
        raise ValueError(f"details for packages not in the schedule: {sorted(unknown)}")
    results = compute_cpm(schedule)
    when = dated(schedule, results)
    workbook = Workbook()
    log = workbook.create_sheet("P&D log", 0)
    activities = workbook.create_sheet("Activities", 1)
    calendars = workbook.create_sheet("Calendar", 2)
    del workbook[workbook.sheetnames[3]]
    _log_sheet(log, schedule, when, results, details or {})
    _activity_sheet(activities, schedule, when, results)
    _calendar_sheet(calendars, schedule)

    fixed = datetime.combine(schedule.data_date, WORKDAY_START)
    workbook.properties.creator = "Synthetic Scheduler"
    workbook.properties.title = f"{schedule.project_code} P&D log (synthetic)"
    workbook.properties.keywords = "synthetic, ReleaseGate"
    workbook.properties.created = fixed
    workbook.properties.modified = fixed
    buffer = io.BytesIO()
    workbook.save(buffer)
    return normalize_zip(buffer.getvalue())
