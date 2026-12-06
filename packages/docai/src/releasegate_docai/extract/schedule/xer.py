"""Primavera P6 XER files, read with the standard library.

XER is P6's tab-separated export: an ``ERMHDR`` line, then tables. Each table is a
``%T`` line with its name, a ``%F`` line with the column names and ``%R`` lines with
the rows; ``%E`` ends the file. Rows may drop trailing empty fields. Each row keeps its
physical line number in the file, which citations use.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from releasegate_core.records import ActivityLink, Grounded, LinkType, ScheduleActivity
from releasegate_docai.extract.schedule.common import (
    Citer,
    field_date,
    is_delivery,
    package_tag,
    whole_days,
)

XER_HEADER = b"ERMHDR"


class XerError(ValueError):
    """The bytes are not an XER export."""


@dataclass(frozen=True, slots=True)
class XerRow:
    """One ``%R`` line: its values by column name and its line number in the file."""

    line: int
    values: dict[str, str]

    def get(self, column: str) -> str:
        """The value printed in ``column``, trimmed; empty when the column is absent."""
        return self.values.get(column, "").strip()


@dataclass(frozen=True, slots=True)
class XerTable:
    name: str
    columns: tuple[str, ...]
    rows: list[XerRow] = field(default_factory=list[XerRow])


@dataclass(frozen=True, slots=True)
class XerFile:
    tables: dict[str, XerTable]

    def rows(self, table: str) -> list[XerRow]:
        """The rows of ``table``; empty when the file has no such table."""
        found = self.tables.get(table)
        return found.rows if found is not None else []


def _decode(data: bytes) -> str:
    # P6 writes the Windows code page of the exporting machine; UTF-8 is also common.
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def parse_xer(data: bytes) -> XerFile:
    """Every table of an XER export. Raises :class:`XerError` for anything else."""
    if not data.lstrip(b"\xef\xbb\xbf").startswith(XER_HEADER):
        raise XerError("no ERMHDR line: not a P6 XER export")
    tables: dict[str, XerTable] = {}
    current: XerTable | None = None
    for number, line in enumerate(_decode(data).splitlines(), start=1):
        marker, _, rest = line.partition("\t")
        if marker == "%T":
            current = XerTable(name=rest.strip(), columns=())
            tables[current.name] = current
        elif marker == "%F":
            if current is None:
                raise XerError(f"line {number}: a %F line before any %T line")
            current = XerTable(name=current.name, columns=tuple(rest.split("\t")))
            tables[current.name] = current
        elif marker == "%R":
            if current is None or not current.columns:
                raise XerError(f"line {number}: a %R line before its %F line")
            cells = rest.split("\t")
            if len(cells) > len(current.columns):
                raise XerError(
                    f"line {number}: {len(cells)} values for {len(current.columns)} columns"
                )
            values = dict(zip(current.columns, cells, strict=False))
            current.rows.append(XerRow(line=number, values=values))
        elif marker == "%E":
            break
    return XerFile(tables=tables)


LINK_TYPES = {
    "PR_FS": LinkType.FS,
    "PR_SS": LinkType.SS,
    "PR_FF": LinkType.FF,
    "PR_SF": LinkType.SF,
}

FINISH_CONSTRAINTS = frozenset({"CS_MEOB", "CS_MEO", "CS_MANDFIN"})
"""Finish-on-or-before, finish-on and mandatory-finish constraints. On a delivery
milestone, their date is the required-on-site date."""

SKIPPED_TYPES = frozenset({"TT_WBS"})
"""WBS summary activities carry no work of their own."""


@dataclass(slots=True)
class _Task:
    """One TASK row, read with the hours per day of its own calendar."""

    row: XerRow
    citer: Citer
    hours: Decimal | None
    calendar: str | None

    def grounded(self, column: str) -> Grounded[str] | None:
        text = self.row.get(column)
        if not text:
            return None
        evidence = self.citer.evidence(text, sheet="TASK", row=self.row.line, column=column)
        return Grounded[str](value=text, evidence=evidence)

    def day(self, column: str) -> Grounded[date] | None:
        text = self.grounded(column)
        if text is None:
            return None
        day = field_date(text.value)
        if day is None:
            detail = f"line {self.row.line}: {text.value!r}"
            self.citer.issue(f"schedule.{column}", "unreadable", detail)
            return None
        return Grounded[date](value=day, evidence=text.evidence)

    def days(self, column: str) -> tuple[int | None, Grounded[str] | None]:
        """Hours in ``column`` as whole working days, with the field that prints them."""
        text = self.grounded(column)
        if text is None:
            return None, None
        if self.hours is None:
            self.citer.issue(
                f"schedule.{column}",
                "unresolved",
                f"line {self.row.line}: the activity calendar gives no hours per day",
            )
            return None, text
        days = whole_days(text.value, self.hours)
        if days is None:
            self.citer.issue(
                f"schedule.{column}",
                "inexact",
                f"line {self.row.line}: {text.value} hours is not a whole number of "
                f"{self.hours}-hour days",
            )
        return days, text


def _calendars(xer: XerFile) -> dict[str, tuple[str, Decimal | None]]:
    found: dict[str, tuple[str, Decimal | None]] = {}
    for row in xer.rows("CALENDAR"):
        try:
            hours: Decimal | None = Decimal(row.get("day_hr_cnt"))
        except InvalidOperation:
            hours = None
        found[row.get("clndr_id")] = (row.get("clndr_name"), hours if hours else None)
    return found


def _links(xer: XerFile, tasks: dict[str, _Task], citer: Citer) -> dict[str, list[ActivityLink]]:
    links: dict[str, list[ActivityLink]] = {task_id: [] for task_id in tasks}
    for row in xer.rows("TASKPRED"):
        successor = tasks.get(row.get("task_id"))
        predecessor = tasks.get(row.get("pred_task_id"))
        kind = LINK_TYPES.get(row.get("pred_type"))
        if successor is None or predecessor is None or kind is None:
            citer.issue(
                "schedule.link",
                "unresolved",
                f"line {row.line}: link to an activity or of a type not in this file",
            )
            continue
        lag = row.get("lag_hr_cnt") or "0"
        lag_days = whole_days(lag, successor.hours) if successor.hours else None
        if lag_days is None:
            citer.issue(
                "schedule.link",
                "inexact",
                f"line {row.line}: a lag of {lag} hours is not a whole number of days",
            )
            continue
        links[row.get("task_id")].append(
            ActivityLink(
                predecessor=predecessor.row.get("task_code"), link_type=kind, lag_days=lag_days
            )
        )
    return links


def activities_from_xer(xer: XerFile, citer: Citer) -> list[ScheduleActivity]:
    """The activities of every TASK row, each value cited by its line and column.

    Durations, float and lags are printed in hours and converted with the hours per day
    of the activity's own calendar; a conversion that is not exact is an issue and the
    value is left out. A delivery milestone's finish constraint date is its
    required-on-site date.
    """
    calendars = _calendars(xer)
    tasks: dict[str, _Task] = {}
    for row in xer.rows("TASK"):
        if not row.get("task_code") or row.get("task_type") in SKIPPED_TYPES:
            continue
        name, hours = calendars.get(row.get("clndr_id"), (None, None))
        tasks[row.get("task_id")] = _Task(row=row, citer=citer, hours=hours, calendar=name)
    links = _links(xer, tasks, citer)
    activities: list[ScheduleActivity] = []
    for task_id, task in tasks.items():
        code = task.row.get("task_code")
        name = task.grounded("task_name")
        if name is None:
            detail = f"line {task.row.line}: {code} has no name"
            citer.issue("schedule.task_name", "missing", detail)
            continue
        duration, _ = task.days("target_drtn_hr_cnt")
        float_days, float_text = task.days("total_float_hr_cnt")
        total_float = (
            Grounded[int](value=float_days, evidence=float_text.evidence, unit="days")
            if float_days is not None and float_text is not None
            else None
        )
        ros = (
            task.day("cstr_date")
            if task.row.get("cstr_type") in FINISH_CONSTRAINTS and is_delivery(name.value, code)
            else None
        )
        activities.append(
            ScheduleActivity(
                doc_id=citer.doc_id,
                activity_code=code,
                name=name,
                package_tag=package_tag(name),
                duration_days=duration,
                start_date=task.day("act_start_date") or task.day("early_start_date"),
                finish_date=task.day("act_end_date") or task.day("early_end_date"),
                ros_date=ros,
                total_float_days=total_float,
                critical=total_float.value <= 0 if total_float is not None else None,
                calendar=task.calendar,
                predecessors=links[task_id],
            )
        )
    return activities


__all__ = [
    "XER_HEADER",
    "XerError",
    "XerFile",
    "XerRow",
    "XerTable",
    "activities_from_xer",
    "parse_xer",
]
