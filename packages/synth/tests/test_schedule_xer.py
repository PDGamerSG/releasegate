from __future__ import annotations

from datetime import date, datetime
from typing import Any, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from xerparser import Xer  # pyright: ignore[reportMissingTypeStubs]

from releasegate_synth.documents.xer import calendar_data, excel_serial, render_xer
from releasegate_synth.schedule import (
    Activity,
    PackagePlan,
    Relationship,
    Schedule,
    ScheduleCalendar,
    WorkdayIndex,
    compute_cpm,
    dated,
    package_schedule,
)

MONDAY = date(2026, 9, 7)
CALENDAR = ScheduleCalendar(
    id="1",
    name="Project 5x8",
    holidays=frozenset({date(2026, 11, 26), date(2026, 12, 25)}),
)
FACTORY = ScheduleCalendar(id="2", name="Factory 6x8", workdays=frozenset(range(6)))


def _read(schedule: Schedule) -> Any:
    return cast(Any, Xer)(render_xer(schedule).decode("cp1252"))


def _small(ros: date | None = None) -> Schedule:
    return Schedule(
        project_code="ALPHA",
        project_name="Synthetic Project Alpha",
        data_date=MONDAY,
        calendar=CALENDAR,
        activities=[
            Activity(code="A", name="Start work", duration_days=3),
            Activity(code="B", name="Short branch", duration_days=2),
            Activity(code="C", name="Long branch", duration_days=5, ros_date=ros),
            Activity(code="D", name="Finish", duration_days=0),
        ],
        relationships=[
            Relationship(predecessor="A", successor="B"),
            Relationship(predecessor="A", successor="C"),
            Relationship(predecessor="B", successor="D", lag_days=1),
            Relationship(predecessor="C", successor="D"),
        ],
    )


def _alpha() -> Schedule:
    return package_schedule(
        project_code="ALPHA",
        project_name="Synthetic Project Alpha",
        data_date=MONDAY,
        calendar=CALENDAR,
        other_calendars=(FACTORY,),
        packages=[
            PackagePlan(
                tag="SWGR-A",
                description="480V switchgear",
                ros_date=date(2027, 6, 30),
                lead_time_days=150,
            ),
            PackagePlan(
                tag="XFMR-1",
                description="Pad-mounted transformer",
                ros_date=date(2027, 3, 1),
                lead_time_days=160,
            ),
        ],
    )


def test_cpm_on_a_hand_checked_network() -> None:
    results = compute_cpm(_small())
    assert (results["A"].early_start, results["A"].early_finish) == (0, 3)
    assert results["C"].early_finish == 8
    assert results["B"].early_finish == 5
    assert results["D"].early_start == 8
    assert results["B"].total_float_days == 2
    assert results["B"].free_float_days == 2
    assert [results[c].total_float_days for c in "ACD"] == [0, 0, 0]


def test_a_ros_constraint_earlier_than_the_early_finish_gives_negative_float() -> None:
    results = compute_cpm(_small(ros=date(2026, 9, 14)))
    # C can finish no earlier than Wednesday 16 September, two working days late.
    assert results["C"].total_float_days == -2
    assert results["A"].total_float_days == -2
    assert results["B"].total_float_days == 2


def test_workday_index_skips_weekends_and_holidays() -> None:
    index = WorkdayIndex(CALENDAR, date(2026, 11, 25))
    assert index.date_of(1) == date(2026, 11, 27)
    assert index.date_of(2) == date(2026, 11, 30)
    assert index.date_of(-1) == date(2026, 11, 24)
    assert index.end_index(date(2026, 11, 30)) == 3
    assert index.end_index(date(2026, 11, 24)) == 0
    assert index.end_index(date(2026, 11, 23)) == -1


def test_data_date_on_a_weekend_starts_on_monday() -> None:
    assert WorkdayIndex(CALENDAR, date(2026, 9, 5)).origin == MONDAY


def test_dated_results_use_working_hours() -> None:
    schedule = _small()
    when = dated(schedule, compute_cpm(schedule))
    assert when["A"].early_start == datetime(2026, 9, 7, 8, 0)
    assert when["A"].early_finish == datetime(2026, 9, 9, 17, 0)
    assert when["D"].early_finish == datetime(2026, 9, 16, 17, 0)


def test_schedule_rejects_loops_and_dangling_links() -> None:
    activities = [
        Activity(code="A", name="a", duration_days=1),
        Activity(code="B", name="b", duration_days=1),
    ]
    with pytest.raises(ValueError, match="loop"):
        Schedule(
            project_code="X",
            project_name="X",
            data_date=MONDAY,
            calendar=CALENDAR,
            activities=activities,
            relationships=[
                Relationship(predecessor="A", successor="B"),
                Relationship(predecessor="B", successor="A"),
            ],
        )
    with pytest.raises(ValueError, match="dangling"):
        Schedule(
            project_code="X",
            project_name="X",
            data_date=MONDAY,
            calendar=CALENDAR,
            activities=activities,
            relationships=[Relationship(predecessor="A", successor="Z")],
        )


def test_xer_opens_with_xerparser_and_float_matches_cpm() -> None:
    schedule = _alpha()
    xer = _read(schedule)
    results = compute_cpm(schedule)
    tasks = {t.task_code: t for t in xer.tasks.values()}
    assert set(tasks) == {a.code for a in schedule.activities}
    for code, result in results.items():
        assert tasks[code].total_float == result.total_float_days, code
        assert tasks[code].original_duration == schedule.activity(code).duration_days
    # The transformer's ROS is too early for its lead time: the chain runs negative.
    assert results["XFMR-1-ROS"].total_float_days < 0
    assert tasks["XFMR-1-ROS"].is_critical


def test_xer_dates_match_the_generator() -> None:
    schedule = _alpha()
    xer = _read(schedule)
    when = dated(schedule, compute_cpm(schedule))
    for task in xer.tasks.values():
        expected = when[task.task_code]
        assert task.early_start_date == expected.early_start
        assert task.early_end_date == expected.early_finish
        assert task.late_start_date == expected.late_start
        assert task.late_end_date == expected.late_finish


def test_xer_carries_ros_dates_as_finish_on_or_before_constraints() -> None:
    xer = _read(_alpha())
    tasks = {t.task_code: t for t in xer.tasks.values()}
    ros = tasks["SWGR-A-ROS"]
    assert ros.cstr_type == "CS_MEOB"
    assert ros.cstr_date == datetime(2027, 6, 30, 17, 0)
    assert ros.type.is_milestone
    assert tasks["SWGR-A-MFG"].cstr_type is None


def test_xer_relationships_and_project() -> None:
    schedule = _alpha()
    xer = _read(schedule)
    assert len(xer.relationships) == len(schedule.relationships)
    links = {
        (r.predecessor.task_code, r.successor.task_code, r.link, r.lag)
        for r in xer.relationships.values()
    }
    assert ("SWGR-A-REL", "SWGR-A-MFG", "FS", 0) in links
    project = next(iter(xer.projects.values()))
    assert project.short_name == "ALPHA"
    assert project.data_date == datetime(2026, 9, 7, 8, 0)
    assert len(project.tasks) == len(schedule.activities)


def test_xer_calendars_round_trip() -> None:
    xer = _read(_alpha())
    calendars = {c.name: c for c in xer.calendars.values()}
    project = calendars["Project 5x8"]
    assert project.is_default
    assert [d for d, w in project.work_week.items() if w.hours] == [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
    ]
    assert all(w.hours == 8 for w in project.work_week.values() if w.hours)
    assert sorted(project.holidays) == [datetime(2026, 11, 26), datetime(2026, 12, 25)]
    assert calendars["Factory 6x8"].work_week["Saturday"].hours == 8
    assert not calendars["Factory 6x8"].work_week["Sunday"].hours


def test_calendar_blob_and_excel_serials() -> None:
    assert excel_serial(date(2026, 1, 1)) == 46023
    blob = calendar_data(CALENDAR)
    assert blob.startswith("(0||CalendarData()(")
    assert "(d|46352)" in blob


def test_xer_is_deterministic_and_cp1252() -> None:
    first = render_xer(_alpha())
    assert first == render_xer(_alpha())
    assert first.startswith(b"ERMHDR\t19.12\t2026-09-07\t")
    assert first.rstrip().endswith(b"%E")


@st.composite
def _networks(draw: st.DrawFn) -> Schedule:
    size = draw(st.integers(min_value=1, max_value=12))
    durations = draw(st.lists(st.integers(0, 30), min_size=size, max_size=size))
    activities = [
        Activity(code=f"T{i}", name=f"Task {i}", duration_days=d) for i, d in enumerate(durations)
    ]
    relationships: list[Relationship] = []
    for successor in range(1, size):
        for predecessor in draw(st.sets(st.integers(0, successor - 1), max_size=3)):
            lag = draw(st.integers(0, 5))
            relationships.append(
                Relationship(predecessor=f"T{predecessor}", successor=f"T{successor}", lag_days=lag)
            )
    ros_on = draw(st.sets(st.integers(0, size - 1), max_size=2))
    offsets = draw(st.lists(st.integers(-20, 200), min_size=size, max_size=size))
    activities = [
        a.model_copy(update={"ros_date": date.fromordinal(MONDAY.toordinal() + offsets[i])})
        if i in ros_on
        else a
        for i, a in enumerate(activities)
    ]
    return Schedule(
        project_code="PROP",
        project_name="Property network",
        data_date=MONDAY,
        calendar=CALENDAR,
        activities=activities,
        relationships=relationships,
    )


@settings(max_examples=60, deadline=None)
@given(_networks())
def test_cpm_invariants_and_xer_round_trip(schedule: Schedule) -> None:
    results = compute_cpm(schedule)
    for rel in schedule.relationships:
        before, after = results[rel.predecessor], results[rel.successor]
        assert after.early_start >= before.early_finish + rel.lag_days
        assert before.late_finish <= after.late_start - rel.lag_days
    for result in results.values():
        assert result.late_start - result.early_start == result.total_float_days
    if not any(a.ros_date for a in schedule.activities):
        assert min(r.total_float_days for r in results.values()) == 0
        for result in results.values():
            assert 0 <= result.free_float_days <= result.total_float_days
    tasks = {t.task_code: t for t in _read(schedule).tasks.values()}
    for code, result in results.items():
        assert tasks[code].total_float == result.total_float_days
