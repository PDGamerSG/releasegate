"""Critical path and float: a hand-checked network, the generator's own CPM, every
synthetic XER, and the cases that must be reported instead of raised.

The hand-checked network runs on a Monday-to-Friday calendar from Monday 1 March 2027:

* A, 5 days. B, 3 days, FS A + 2. C, 4 days, SS A + 1. D, 2 days, FF B and FS C.
  E, 1 day, SF C + 3.
* Forward: A 0-5, B 7-10, C 1-5, D 8-10, E 3-4. The project finishes at 10.
* Backward: D 8-10, E 9-10, B 7-10, C 4-8 (FS D), A 0-5 (FS B + 2).
* Total float: A 0, B 0, C 3, D 0, E 6. Free float: A 0, B 0, C 0, D 0, E 6.
"""

from __future__ import annotations

from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from releasegate_core.records import ActivityLink, Grounded, LinkType, ScheduleActivity
from releasegate_schedule.calendars import WorkCalendar
from releasegate_schedule.critical_path import CpmIssueCode, critical_path
from releasegate_synth.schedule import (
    PackagePlan,
    ScheduleCalendar,
    compute_cpm,
    package_schedule,
)

from .conftest import cite

WEEKDAYS = WorkCalendar(name="weekdays", workdays=frozenset({0, 1, 2, 3, 4}))
MONDAY = date(2027, 3, 1)


def act(
    code: str,
    duration: int | None,
    *links: tuple[str, LinkType, int],
    ros: date | None = None,
    printed: int | None = None,
    critical: bool | None = None,
    calendar: str | None = None,
    package: str | None = None,
) -> ScheduleActivity:
    return ScheduleActivity(
        doc_id="schedule",
        activity_code=code,
        name=Grounded[str](value=code, evidence=cite("schedule", code)),
        package_tag=Grounded[str](value=package, evidence=cite("schedule", package))
        if package
        else None,
        duration_days=duration,
        ros_date=Grounded[date](value=ros, evidence=cite("schedule", str(ros))) if ros else None,
        total_float_days=Grounded[int](value=printed, evidence=cite("schedule", f"TF {printed}"))
        if printed is not None
        else None,
        critical=critical,
        calendar=calendar,
        predecessors=[
            ActivityLink(predecessor=p, link_type=t, lag_days=lag) for p, t, lag in links
        ],
    )


NETWORK = [
    act("A", 5),
    act("B", 3, ("A", LinkType.FS, 2)),
    act("C", 4, ("A", LinkType.SS, 1)),
    act("D", 2, ("B", LinkType.FF, 0), ("C", LinkType.FS, 0)),
    act("E", 1, ("C", LinkType.SF, 3)),
]


def test_forward_and_backward_pass_with_every_link_type() -> None:
    result = critical_path(NETWORK, WEEKDAYS, MONDAY)
    assert result.computed
    assert result.issues == []
    got = {
        a.activity_code: (a.early_start, a.early_finish, a.late_start, a.late_finish)
        for a in result.activities
    }
    assert got == {
        "A": (0, 5, 0, 5),
        "B": (7, 10, 7, 10),
        "C": (1, 5, 4, 8),
        "D": (8, 10, 8, 10),
        "E": (3, 4, 9, 10),
    }
    floats = {a.activity_code: (a.total_float_days, a.free_float_days) for a in result.activities}
    assert floats == {"A": (0, 0), "B": (0, 0), "C": (3, 0), "D": (0, 0), "E": (6, 6)}
    assert result.critical_path == ["A", "B", "D"]
    b = result.activity("B")
    assert b is not None
    assert (b.early_start_date, b.early_finish_date) == (date(2027, 3, 10), date(2027, 3, 12))
    assert result.project_finish_date == date(2027, 3, 12)


def test_a_ros_date_before_the_early_finish_gives_negative_float() -> None:
    # F follows D (early finish index 10); ROS Wed 10 March is the end of index 7.
    network = [*NETWORK, act("F", 0, ("D", LinkType.FS, 0), ros=date(2027, 3, 10))]
    result = critical_path(network, WEEKDAYS, MONDAY)
    f, d = result.activity("F"), result.activity("D")
    assert f is not None
    assert d is not None
    assert f.total_float_days == -2
    assert d.total_float_days == -2
    assert f.late_finish_date == date(2027, 3, 10)
    assert f.critical


def test_printed_float_is_preferred_and_disagreement_is_reported() -> None:
    network = [*NETWORK[:2], act("C", 4, ("A", LinkType.SS, 1), printed=5), *NETWORK[3:]]
    result = critical_path(network, WEEKDAYS, MONDAY)
    c = result.activity("C")
    assert c is not None
    assert (c.total_float_days, c.computed_total_float_days, c.float_source) == (5, 3, "printed")
    [issue] = result.issues
    assert issue.code is CpmIssueCode.FLOAT_MISMATCH
    assert issue.activities == ["C"]
    assert issue.evidence[0].quote == "TF 5"


def test_a_printed_critical_flag_that_disagrees_is_reported() -> None:
    network = [*NETWORK[:4], act("E", 1, ("C", LinkType.SF, 3), critical=True)]
    result = critical_path(network, WEEKDAYS, MONDAY)
    e = result.activity("E")
    assert e is not None
    assert e.critical
    assert not e.computed_critical
    assert [i.code for i in result.issues] == [CpmIssueCode.CRITICAL_MISMATCH]


def test_a_loop_is_an_issue_not_a_crash() -> None:
    loop = [
        act("A", 5, ("C", LinkType.FS, 0)),
        act("B", 3, ("A", LinkType.FS, 0)),
        act("C", 2, ("B", LinkType.FS, 0)),
    ]
    result = critical_path(loop, WEEKDAYS, MONDAY)
    assert not result.computed
    assert result.activities == []
    [issue] = result.issues
    assert issue.code is CpmIssueCode.CYCLE
    assert set(issue.activities) == {"A", "B", "C"}


def test_a_self_loop_is_an_issue() -> None:
    result = critical_path([act("A", 5, ("A", LinkType.FS, 0))], WEEKDAYS, MONDAY)
    assert [i.code for i in result.issues] == [CpmIssueCode.CYCLE]


@pytest.mark.parametrize(
    ("network", "code"),
    [
        ([act("A", 5), act("B", 3, ("Z", LinkType.FS, 0))], CpmIssueCode.UNKNOWN_PREDECESSOR),
        ([act("A", None), act("B", 3, ("A", LinkType.FS, 0))], CpmIssueCode.MISSING_DURATION),
        ([act("A", 5), act("A", 3)], CpmIssueCode.DUPLICATE_CODE),
    ],
)
def test_broken_networks_stop_the_passes(network: list[ScheduleActivity], code: str) -> None:
    result = critical_path(network, WEEKDAYS, MONDAY)
    assert not result.computed
    assert code in [i.code for i in result.issues]


def test_another_calendar_is_noted_but_computed() -> None:
    result = critical_path([act("A", 5, calendar="factory")], WEEKDAYS, MONDAY)
    assert result.computed
    assert [i.code for i in result.issues] == [CpmIssueCode.CALENDAR_MISMATCH]


def test_an_empty_schedule_has_nothing_to_compute() -> None:
    result = critical_path([], WEEKDAYS, MONDAY)
    assert result.computed
    assert result.activities == []


# --- against the synthetic schedule generator ----------------------------------------


@st.composite
def plans(draw: st.DrawFn) -> list[PackagePlan]:
    count = draw(st.integers(min_value=1, max_value=4))
    return [
        PackagePlan(
            tag=f"PKG-{n}",
            description=f"Package {n}",
            ros_date=draw(st.dates(date(2026, 6, 1), date(2028, 12, 31))),
            lead_time_days=draw(st.integers(min_value=1, max_value=300)),
            submittal_days=draw(st.integers(min_value=1, max_value=40)),
            review_days=draw(st.integers(min_value=1, max_value=30)),
            transit_days=draw(st.integers(min_value=1, max_value=30)),
            install_days=draw(st.integers(min_value=1, max_value=40)),
        )
        for n in range(count)
    ]


@settings(max_examples=60, deadline=None)
@given(
    plans(),
    st.dates(date(2026, 1, 1), date(2027, 6, 30)),
    st.frozensets(st.integers(min_value=0, max_value=6), min_size=1),
    st.frozensets(st.dates(date(2026, 1, 1), date(2029, 6, 30)), max_size=30),
)
def test_floats_match_the_generators_cpm(
    packages: list[PackagePlan],
    data_date: date,
    workdays: frozenset[int],
    holidays: frozenset[date],
) -> None:
    calendar = ScheduleCalendar(id="1", name="drawn", workdays=workdays, holidays=holidays)
    schedule = package_schedule(
        project_code="SYN",
        project_name="Synthetic",
        data_date=data_date,
        calendar=calendar,
        packages=packages,
    )
    expected = compute_cpm(schedule)
    records = [
        act(
            a.code,
            a.duration_days,
            *(
                (r.predecessor, LinkType.FS, r.lag_days)
                for r in schedule.relationships
                if r.successor == a.code
            ),
            ros=a.ros_date,
            package=a.package_tag,
        )
        for a in schedule.activities
    ]
    ours = critical_path(
        records, WorkCalendar(name="drawn", workdays=workdays, holidays=holidays), data_date
    )
    assert ours.computed
    for code, theirs in expected.items():
        mine = ours.activity(code)
        assert mine is not None
        assert mine.total_float_days == theirs.total_float_days, code
        assert mine.free_float_days == theirs.free_float_days, code
        assert (mine.early_start, mine.late_finish) == (theirs.early_start, theirs.late_finish)
