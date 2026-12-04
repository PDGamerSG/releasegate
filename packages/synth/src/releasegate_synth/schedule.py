"""Synthetic project schedules and the generator's own critical path calculation.

A schedule here is what the release window needs from the master schedule: activities with
working-day durations, finish-to-start logic with lags, one working calendar, and
"finish on or before" constraints on delivery milestones at the required-on-site (ROS)
dates. The generator computes early and late dates and total float itself, writes them
into the exported files, and tests check that what a reader finds matches.

Time is counted in working days from the data date. Index 0 is the first working day on or
after the data date. An activity that starts at index ``s`` and lasts ``d`` days finishes at
the end of working day ``s + d - 1``.
"""

from __future__ import annotations

import graphlib
import itertools
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

WORKDAY_START = time(8, 0)


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ScheduleCalendar(_Model):
    id: Annotated[str, Field(pattern=r"^[0-9]+$")]
    name: Annotated[str, Field(min_length=1)]
    workdays: frozenset[Annotated[int, Field(ge=0, le=6)]] = frozenset({0, 1, 2, 3, 4})
    """Monday is 0."""
    holidays: frozenset[date] = frozenset()
    hours_per_day: Annotated[int, Field(ge=2, le=14, multiple_of=2)] = 8
    """Worked as two equal shifts from 08:00 with a one-hour break between them."""

    def is_workday(self, day: date) -> bool:
        return day.weekday() in self.workdays and day not in self.holidays

    @property
    def shifts(self) -> tuple[tuple[time, time], tuple[time, time]]:
        half = self.hours_per_day // 2
        lunch = WORKDAY_START.hour + half
        return (
            (WORKDAY_START, time(lunch, 0)),
            (time(lunch + 1, 0), time(lunch + 1 + half, 0)),
        )

    @property
    def finish_time(self) -> time:
        return self.shifts[1][1]


class Activity(_Model):
    code: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9-]*$")]
    name: Annotated[str, Field(min_length=1)]
    duration_days: Annotated[int, Field(ge=0, le=2000)]
    """Working days. Zero makes a milestone."""
    wbs: str = "Electrical"
    package_tag: str | None = None
    ros_date: date | None = None
    """Finish on or before this date: the package must be on site by the end of it."""

    @property
    def is_milestone(self) -> bool:
        return self.duration_days == 0


class Relationship(_Model):
    predecessor: str
    successor: str
    lag_days: Annotated[int, Field(ge=-200, le=2000)] = 0
    kind: Literal["FS"] = "FS"


PACKAGE_STEP_CODES = ("SUB", "REV", "REL", "MFG", "SHP", "ROS", "INS")


class PackagePlan(_Model):
    """One long-lead package's path from submittal to installation."""

    tag: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9-]*$")]
    description: Annotated[str, Field(min_length=1)]
    ros_date: date
    lead_time_days: Annotated[int, Field(ge=1, le=1000)]
    """Working days from release to manufacture until the package ships."""
    submittal_days: Annotated[int, Field(ge=1)] = 15
    review_days: Annotated[int, Field(ge=1)] = 10
    transit_days: Annotated[int, Field(ge=1)] = 5
    install_days: Annotated[int, Field(ge=1)] = 10


class Schedule(_Model):
    synthetic: Literal[True] = True
    project_code: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9]*$")]
    project_name: str
    data_date: date
    calendar: ScheduleCalendar
    """The calendar every activity is scheduled on."""
    other_calendars: tuple[ScheduleCalendar, ...] = ()
    """Exported for reference, for example the factory calendar."""
    activities: Annotated[list[Activity], Field(min_length=1)]
    relationships: list[Relationship] = Field(default_factory=list[Relationship])
    packages: tuple[PackagePlan, ...] = ()
    """The long-lead packages whose step activities the schedule contains."""

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        codes = [a.code for a in self.activities]
        if len(set(codes)) != len(codes):
            raise ValueError("duplicate activity codes")
        known = set(codes)
        for rel in self.relationships:
            if rel.predecessor not in known or rel.successor not in known:
                raise ValueError(f"relationship {rel.predecessor}->{rel.successor} is dangling")
        ids = [self.calendar.id, *(c.id for c in self.other_calendars)]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate calendar ids")
        for plan in self.packages:
            missing = [f"{plan.tag}-{step}" for step in PACKAGE_STEP_CODES]
            missing = [code for code in missing if code not in known]
            if missing:
                raise ValueError(f"package {plan.tag} is missing activities {missing}")
        try:
            self.order()
        except graphlib.CycleError as exc:
            raise ValueError("the schedule logic has a loop") from exc
        return self

    def activity(self, code: str) -> Activity:
        for activity in self.activities:
            if activity.code == code:
                return activity
        raise KeyError(code)

    def order(self) -> list[str]:
        graph: dict[str, set[str]] = {a.code: set() for a in self.activities}
        for rel in self.relationships:
            graph[rel.successor].add(rel.predecessor)
        return list(graphlib.TopologicalSorter(graph).static_order())


class WorkdayIndex:
    """Converts between dates and working-day indexes counted from the data date."""

    def __init__(self, calendar: ScheduleCalendar, data_date: date) -> None:
        self.calendar = calendar
        start = data_date
        while not calendar.is_workday(start):
            start += timedelta(days=1)
        self.origin = start

    def date_of(self, index: int) -> date:
        """The working day with this index (negative indexes count backwards)."""
        day = self.origin
        step = 1 if index >= 0 else -1
        remaining = abs(index)
        while remaining:
            day += timedelta(days=step)
            if self.calendar.is_workday(day):
                remaining -= 1
        return day

    def end_index(self, day: date) -> int:
        """Exclusive index just after the end of ``day``: working days before or on it."""
        if day >= self.origin:
            count = 0
            cursor = self.origin
            while cursor <= day:
                count += self.calendar.is_workday(cursor)
                cursor += timedelta(days=1)
            return count
        count = 0
        cursor = day + timedelta(days=1)
        while cursor < self.origin:
            count += self.calendar.is_workday(cursor)
            cursor += timedelta(days=1)
        return -count


@dataclass(frozen=True)
class CpmResult:
    code: str
    early_start: int
    early_finish: int
    """Exclusive index: the activity is done by the start of this working day."""
    late_start: int
    late_finish: int
    total_float_days: int
    free_float_days: int

    @property
    def critical(self) -> bool:
        return self.total_float_days <= 0


@dataclass(frozen=True)
class DatedResult:
    """CPM results as moments in time, the way scheduling tools print them.

    Work starts at 08:00 and finishes at the calendar's finish time (17:00 for an
    eight-hour day). A milestone sits at the end of the working day before its index, so a
    delivery milestone whose late finish is its ROS date reads "ROS date 17:00".
    """

    result: CpmResult
    early_start: datetime
    early_finish: datetime
    late_start: datetime
    late_finish: datetime


def compute_cpm(schedule: Schedule) -> dict[str, CpmResult]:
    """Forward and backward pass with finish-to-start logic and ROS constraints."""
    index = WorkdayIndex(schedule.calendar, schedule.data_date)
    order = schedule.order()
    preds: dict[str, list[Relationship]] = {code: [] for code in order}
    succs: dict[str, list[Relationship]] = {code: [] for code in order}
    for rel in schedule.relationships:
        preds[rel.successor].append(rel)
        succs[rel.predecessor].append(rel)

    early_start: dict[str, int] = {}
    early_finish: dict[str, int] = {}
    for code in order:
        start = max((early_finish[r.predecessor] + r.lag_days for r in preds[code]), default=0)
        early_start[code] = max(start, 0)
        early_finish[code] = early_start[code] + schedule.activity(code).duration_days

    project_finish = max(early_finish.values())
    late_start: dict[str, int] = {}
    late_finish: dict[str, int] = {}
    for code in reversed(order):
        activity = schedule.activity(code)
        finish = min(
            (late_start[r.successor] - r.lag_days for r in succs[code]), default=project_finish
        )
        if activity.ros_date is not None:
            finish = min(finish, index.end_index(activity.ros_date))
        late_finish[code] = finish
        late_start[code] = finish - activity.duration_days

    return {
        code: CpmResult(
            code=code,
            early_start=early_start[code],
            early_finish=early_finish[code],
            late_start=late_start[code],
            late_finish=late_finish[code],
            total_float_days=late_finish[code] - early_finish[code],
            free_float_days=min(
                (early_start[r.successor] - r.lag_days for r in succs[code]),
                default=project_finish,
            )
            - early_finish[code],
        )
        for code in order
    }


def dated(schedule: Schedule, results: dict[str, CpmResult]) -> dict[str, DatedResult]:
    """Calendar moments for CPM indexes."""
    index = WorkdayIndex(schedule.calendar, schedule.data_date)

    def start(i: int) -> datetime:
        return datetime.combine(index.date_of(i), WORKDAY_START)

    def finish(exclusive: int) -> datetime:
        return datetime.combine(index.date_of(exclusive - 1), schedule.calendar.finish_time)

    def moment(i: int) -> datetime:
        return start(0) if i == 0 else finish(i)

    out: dict[str, DatedResult] = {}
    for code, r in results.items():
        if schedule.activity(code).is_milestone:
            out[code] = DatedResult(
                r,
                moment(r.early_start),
                moment(r.early_finish),
                moment(r.late_start),
                moment(r.late_finish),
            )
        else:
            out[code] = DatedResult(
                r,
                start(r.early_start),
                finish(r.early_finish),
                start(r.late_start),
                finish(r.late_finish),
            )
    return out


PACKAGE_STEPS: tuple[tuple[str, str, str], ...] = (
    ("SUB", "Prepare and submit shop drawings", "Procurement"),
    ("REV", "Engineer review of shop drawings", "Procurement"),
    ("REL", "Release to manufacture", "Procurement"),
    ("MFG", "Manufacture", "Procurement"),
    ("SHP", "Ship to site", "Procurement"),
    ("ROS", "Delivered to site", "Procurement"),
    ("INS", "Install", "Construction"),
)


def package_activities(plan: PackagePlan) -> tuple[list[Activity], list[Relationship]]:
    durations = {
        "SUB": plan.submittal_days,
        "REV": plan.review_days,
        "REL": 0,
        "MFG": plan.lead_time_days,
        "SHP": plan.transit_days,
        "ROS": 0,
        "INS": plan.install_days,
    }
    activities = [
        Activity(
            code=f"{plan.tag}-{step}",
            name=f"{plan.tag} {plan.description}: {name}",
            duration_days=durations[step],
            wbs=wbs,
            package_tag=plan.tag,
            ros_date=plan.ros_date if step == "ROS" else None,
        )
        for step, name, wbs in PACKAGE_STEPS
    ]
    relationships = [
        Relationship(predecessor=a.code, successor=b.code)
        for a, b in itertools.pairwise(activities)
    ]
    return activities, relationships


def package_schedule(
    *,
    project_code: str,
    project_name: str,
    data_date: date,
    calendar: ScheduleCalendar,
    packages: list[PackagePlan],
    commissioning_days: int = 10,
    other_calendars: tuple[ScheduleCalendar, ...] = (),
) -> Schedule:
    """A master-schedule slice: each package's chain, then commissioning and energization."""
    activities: list[Activity] = []
    relationships: list[Relationship] = []
    for plan in packages:
        chain, links = package_activities(plan)
        activities.extend(chain)
        relationships.extend(links)
    activities.append(
        Activity(
            code="COMM",
            name="Commission electrical systems",
            duration_days=commissioning_days,
            wbs="Construction",
        )
    )
    activities.append(
        Activity(
            code="ENERGIZE", name="Permanent power energized", duration_days=0, wbs="Construction"
        )
    )
    relationships.extend(
        Relationship(predecessor=f"{plan.tag}-INS", successor="COMM") for plan in packages
    )
    relationships.append(Relationship(predecessor="COMM", successor="ENERGIZE"))
    return Schedule(
        project_code=project_code,
        project_name=project_name,
        data_date=data_date,
        calendar=calendar,
        other_calendars=other_calendars,
        activities=activities,
        relationships=relationships,
        packages=tuple(packages),
    )
