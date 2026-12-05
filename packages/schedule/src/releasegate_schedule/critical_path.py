"""Critical path and float (RG-058): forward and backward pass over the imported network.

Time is counted in workdays of one calendar from the data date: index 0 is the first
workday on or after it. An activity that starts at index ``s`` and lasts ``d`` workdays
finishes at the end of workday ``s + d - 1``, so its early finish index ``s + d`` is
exclusive. This is the convention of the synthetic schedule generator, so results can be
checked against the floats it writes into the XER.

Relationships carry a type and a lag in workdays:

=====  ====================================  ====================================
Type   Forward pass (successor)               Backward pass (predecessor)
=====  ====================================  ====================================
FS     ``ES >= EF(pred) + lag``              ``LF <= LS(succ) - lag``
SS     ``ES >= ES(pred) + lag``              ``LS <= LS(succ) - lag``
FF     ``EF >= EF(pred) + lag``              ``LF <= LF(succ) - lag``
SF     ``EF >= ES(pred) + lag``              ``LS <= LF(succ) - lag``
=====  ====================================  ====================================

No activity starts before the data date. The late finish of an activity with no
successor is the project's early finish. A required-on-site date is a "finish on or
before" constraint: it caps the late finish at the end of that day. Total float is
``LF - EF``; an activity is critical when its total float is zero or less.

Printed floats are preferred: ``total_float_days`` is the schedule's own value when it
prints one, and every disagreement with the computed value is reported as an issue.
A loop in the logic, a predecessor that is not in the network, a missing duration or a
repeated activity code stops the calculation and is reported, never raised.
"""

from __future__ import annotations

import graphlib
from collections.abc import Sequence
from datetime import date, timedelta
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from releasegate_core.evidence import Evidence
from releasegate_core.records import ActivityLink, LinkType, ScheduleActivity
from releasegate_schedule.calendars import WorkCalendar


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CpmIssueCode(StrEnum):
    CYCLE = "cycle"
    UNKNOWN_PREDECESSOR = "unknown_predecessor"
    MISSING_DURATION = "missing_duration"
    DUPLICATE_CODE = "duplicate_code"
    FLOAT_MISMATCH = "float_mismatch"
    CRITICAL_MISMATCH = "critical_mismatch"
    CALENDAR_MISMATCH = "calendar_mismatch"


STOPPING: frozenset[CpmIssueCode] = frozenset(
    {
        CpmIssueCode.CYCLE,
        CpmIssueCode.UNKNOWN_PREDECESSOR,
        CpmIssueCode.MISSING_DURATION,
        CpmIssueCode.DUPLICATE_CODE,
    }
)
"""Issues that stop the passes: no computed float is given at all."""


class CpmIssue(_Frozen):
    code: CpmIssueCode
    activities: Annotated[list[str], Field(min_length=1)]
    detail: Annotated[str, Field(min_length=1)]
    evidence: list[Evidence] = Field(default_factory=list[Evidence])


class ActivityFloat(_Frozen):
    """One activity's CPM dates and float."""

    activity_code: str
    package_tag: str | None
    duration_days: int
    early_start: int
    early_finish: int
    """Exclusive workday index: done by the start of this workday."""
    late_start: int
    late_finish: int
    early_start_date: date
    early_finish_date: date
    late_start_date: date
    late_finish_date: date
    computed_total_float_days: int
    free_float_days: int
    computed_critical: bool
    printed_total_float_days: int | None
    total_float_days: int
    """The printed float when the schedule prints one, otherwise the computed one."""
    float_source: Literal["printed", "computed"]
    critical: bool
    """The printed critical flag when given, otherwise ``total_float_days <= 0``."""
    evidence: list[Evidence] = Field(default_factory=list[Evidence])


class CriticalPathResult(_Frozen):
    data_date: date
    calendar: str
    computed: bool
    """False when an issue stopped the passes; ``activities`` is then empty."""
    project_finish_date: date | None
    activities: list[ActivityFloat] = Field(default_factory=list[ActivityFloat])
    """In logic order: every activity after its predecessors, ties by code."""
    critical_path: list[str] = Field(default_factory=list[str])
    """Codes of the critical activities, in logic order."""
    issues: list[CpmIssue] = Field(default_factory=list[CpmIssue])

    def activity(self, code: str) -> ActivityFloat | None:
        return next((a for a in self.activities if a.activity_code == code), None)


class _Index:
    """Workday indexes counted from the first workday on or after the data date."""

    def __init__(self, calendar: WorkCalendar, data_date: date) -> None:
        self.calendar = calendar
        self.origin = calendar.roll_forward(data_date)

    def date_of(self, index: int) -> date:
        return self.calendar.add_workdays(self.origin, index)

    def finish_date(self, exclusive: int) -> date:
        """The workday an activity with this exclusive finish index finishes on."""
        return self.origin if exclusive == 0 else self.date_of(exclusive - 1)

    def end_index(self, day: date) -> int:
        """Exclusive index just after the end of ``day``."""
        return self.calendar.workdays_between(self.origin - timedelta(days=1), day)


def critical_path(
    activities: Sequence[ScheduleActivity], calendar: WorkCalendar, data_date: date
) -> CriticalPathResult:
    """Forward and backward pass over ``activities`` on ``calendar`` from ``data_date``."""
    issues = _structure_issues(activities, calendar)
    stopped = any(i.code in STOPPING for i in issues)
    by_code = {a.activity_code: a for a in activities}
    order: list[str] = []
    if not stopped:
        order, cycle = _order(activities)
        if cycle:
            issues.append(
                CpmIssue(
                    code=CpmIssueCode.CYCLE,
                    activities=cycle,
                    detail="The schedule logic loops: " + " -> ".join(cycle) + ".",
                )
            )
            stopped = True
    if stopped:
        return CriticalPathResult(
            data_date=data_date,
            calendar=calendar.name,
            computed=False,
            project_finish_date=None,
            issues=issues,
        )

    index = _Index(calendar, data_date)
    duration = {code: by_code[code].duration_days or 0 for code in order}
    successors: dict[str, list[tuple[str, ActivityLink]]] = {code: [] for code in order}
    for code in order:
        for link in by_code[code].predecessors:
            successors[link.predecessor].append((code, link))

    es: dict[str, int] = {}
    ef: dict[str, int] = {}
    for code in order:
        start = 0
        for link in by_code[code].predecessors:
            start = max(start, _earliest(link, es, ef, duration[code]))
        es[code] = start
        ef[code] = start + duration[code]
    finish = max(ef.values(), default=0)

    ls: dict[str, int] = {}
    lf: dict[str, int] = {}
    for code in reversed(order):
        late = finish
        for successor, link in successors[code]:
            late = min(late, _latest(link, successor, ls, lf, duration[code]))
        ros = by_code[code].ros_date
        if ros is not None:
            late = min(late, index.end_index(ros.value))
        lf[code] = late
        ls[code] = late - duration[code]

    results: list[ActivityFloat] = []
    for code in order:
        activity = by_code[code]
        total = lf[code] - ef[code]
        free = (
            min(_free(link, successor, es, ef) for successor, link in successors[code])
            if successors[code]
            else finish - ef[code]
        )
        printed = activity.total_float_days
        chosen = printed.value if printed is not None else total
        evidence = [printed.evidence] if printed is not None else []
        if printed is not None and printed.value != total:
            issues.append(
                CpmIssue(
                    code=CpmIssueCode.FLOAT_MISMATCH,
                    activities=[code],
                    detail=f"{code}: the schedule prints {printed.value} days of total float; "
                    f"the critical path calculation gives {total}.",
                    evidence=evidence,
                )
            )
        critical = activity.critical if activity.critical is not None else chosen <= 0
        if activity.critical is not None and activity.critical != (total <= 0):
            issues.append(
                CpmIssue(
                    code=CpmIssueCode.CRITICAL_MISMATCH,
                    activities=[code],
                    detail=f"{code}: the schedule marks it "
                    f"{'critical' if activity.critical else 'not critical'}; the calculation "
                    f"gives {total} days of total float.",
                    evidence=evidence,
                )
            )
        milestone = duration[code] == 0
        results.append(
            ActivityFloat(
                activity_code=code,
                package_tag=activity.package_tag.value if activity.package_tag else None,
                duration_days=duration[code],
                early_start=es[code],
                early_finish=ef[code],
                late_start=ls[code],
                late_finish=lf[code],
                early_start_date=index.finish_date(es[code])
                if milestone
                else index.date_of(es[code]),
                early_finish_date=index.finish_date(ef[code]),
                late_start_date=index.finish_date(ls[code])
                if milestone
                else index.date_of(ls[code]),
                late_finish_date=index.finish_date(lf[code]),
                computed_total_float_days=total,
                free_float_days=free,
                computed_critical=total <= 0,
                printed_total_float_days=printed.value if printed is not None else None,
                total_float_days=chosen,
                float_source="printed" if printed is not None else "computed",
                critical=critical,
                evidence=evidence,
            )
        )
    return CriticalPathResult(
        data_date=data_date,
        calendar=calendar.name,
        computed=True,
        project_finish_date=index.finish_date(finish),
        activities=results,
        critical_path=[r.activity_code for r in results if r.critical],
        issues=issues,
    )


def _structure_issues(
    activities: Sequence[ScheduleActivity], calendar: WorkCalendar
) -> list[CpmIssue]:
    issues: list[CpmIssue] = []
    seen: dict[str, int] = {}
    for activity in activities:
        seen[activity.activity_code] = seen.get(activity.activity_code, 0) + 1
    repeated = sorted(code for code, count in seen.items() if count > 1)
    if repeated:
        issues.append(
            CpmIssue(
                code=CpmIssueCode.DUPLICATE_CODE,
                activities=repeated,
                detail="Activity codes appear more than once: " + ", ".join(repeated) + ".",
            )
        )
    for activity in activities:
        code = activity.activity_code
        if activity.duration_days is None:
            issues.append(
                CpmIssue(
                    code=CpmIssueCode.MISSING_DURATION,
                    activities=[code],
                    detail=f"{code} has no duration, so no date after it can be computed.",
                )
            )
        unknown = sorted({link.predecessor for link in activity.predecessors} - seen.keys())
        if unknown:
            issues.append(
                CpmIssue(
                    code=CpmIssueCode.UNKNOWN_PREDECESSOR,
                    activities=[code, *unknown],
                    detail=f"{code} follows activities that are not in the schedule: "
                    + ", ".join(unknown)
                    + ".",
                )
            )
        if activity.calendar is not None and activity.calendar != calendar.name:
            issues.append(
                CpmIssue(
                    code=CpmIssueCode.CALENDAR_MISMATCH,
                    activities=[code],
                    detail=f"{code} is scheduled on {activity.calendar!r}; its float was "
                    f"computed on {calendar.name!r}.",
                )
            )
    return issues


def _order(activities: Sequence[ScheduleActivity]) -> tuple[list[str], list[str]]:
    """Codes in logic order (predecessors first, ties by code), or a loop found."""
    graph: dict[str, set[str]] = {
        a.activity_code: {link.predecessor for link in a.predecessors} for a in activities
    }
    sorter = graphlib.TopologicalSorter(graph)
    try:
        sorter.prepare()
    except graphlib.CycleError as exc:
        cycle: list[str] = list(exc.args[1])
        return [], cycle
    order: list[str] = []
    while sorter.is_active():
        ready = sorted(sorter.get_ready())
        order += ready
        sorter.done(*ready)
    return order, []


def _earliest(link: ActivityLink, es: dict[str, int], ef: dict[str, int], duration: int) -> int:
    """The earliest start the link allows its successor."""
    p = link.predecessor
    match link.link_type:
        case LinkType.FS:
            return ef[p] + link.lag_days
        case LinkType.SS:
            return es[p] + link.lag_days
        case LinkType.FF:
            return ef[p] + link.lag_days - duration
        case LinkType.SF:
            return es[p] + link.lag_days - duration


def _latest(
    link: ActivityLink, successor: str, ls: dict[str, int], lf: dict[str, int], duration: int
) -> int:
    """The latest finish the link allows its predecessor."""
    match link.link_type:
        case LinkType.FS:
            return ls[successor] - link.lag_days
        case LinkType.SS:
            return ls[successor] - link.lag_days + duration
        case LinkType.FF:
            return lf[successor] - link.lag_days
        case LinkType.SF:
            return lf[successor] - link.lag_days + duration


def _free(link: ActivityLink, successor: str, es: dict[str, int], ef: dict[str, int]) -> int:
    """Workdays the predecessor can slip before the link delays ``successor``."""
    p = link.predecessor
    match link.link_type:
        case LinkType.FS:
            return es[successor] - link.lag_days - ef[p]
        case LinkType.SS:
            return es[successor] - link.lag_days - es[p]
        case LinkType.FF:
            return ef[successor] - link.lag_days - ef[p]
        case LinkType.SF:
            return ef[successor] - link.lag_days - es[p]


__all__ = [
    "STOPPING",
    "ActivityFloat",
    "CpmIssue",
    "CpmIssueCode",
    "CriticalPathResult",
    "critical_path",
]
