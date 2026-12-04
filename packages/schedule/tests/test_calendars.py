"""Working-day calendars: hand-checked cases around the 2026 year end.

December 2026: Friday 25 is Christmas, the weekend is 26-27, Thursday 31 is a workday.
January 2027: Friday 1 is New Year's Day, Tuesday 26 is a holiday in the office calendar.
"""

from datetime import date

import pytest
from pydantic import ValidationError

from releasegate_core.policy import CalendarPolicy
from releasegate_schedule.calendars import CalendarError, WorkCalendar

OFFICE = WorkCalendar(
    name="office",
    workdays=frozenset({0, 1, 2, 3, 4}),
    holidays=frozenset({date(2026, 12, 25), date(2027, 1, 1), date(2027, 1, 26)}),
)
FACTORY6 = WorkCalendar(
    name="six-day factory",
    workdays=frozenset({0, 1, 2, 3, 4, 5}),
    holidays=frozenset({date(2026, 12, 25), date(2027, 1, 1)}),
)


@pytest.mark.parametrize(
    ("calendar", "day", "expected"),
    [
        (OFFICE, date(2026, 12, 24), True),
        (OFFICE, date(2026, 12, 25), False),  # holiday on a weekday
        (OFFICE, date(2026, 12, 26), False),  # Saturday
        (OFFICE, date(2027, 1, 26), False),
        (FACTORY6, date(2026, 12, 26), True),  # Saturday is worked
        (FACTORY6, date(2026, 12, 27), False),  # Sunday is not
        (FACTORY6, date(2027, 1, 26), True),  # not a factory holiday
    ],
)
def test_is_workday(calendar: WorkCalendar, day: date, expected: bool) -> None:
    assert calendar.is_workday(day) is expected


@pytest.mark.parametrize(
    ("calendar", "day", "n", "expected"),
    [
        (OFFICE, date(2026, 12, 18), 1, date(2026, 12, 21)),  # over a weekend
        (OFFICE, date(2026, 12, 24), 1, date(2026, 12, 28)),  # over Christmas and a weekend
        (OFFICE, date(2026, 12, 31), 1, date(2027, 1, 4)),  # over New Year's Day
        (OFFICE, date(2027, 1, 4), -1, date(2026, 12, 31)),
        (OFFICE, date(2026, 12, 28), -1, date(2026, 12, 24)),
        (OFFICE, date(2026, 12, 21), 10, date(2027, 1, 6)),
        (OFFICE, date(2027, 1, 6), -10, date(2026, 12, 21)),
        (OFFICE, date(2027, 1, 25), 1, date(2027, 1, 27)),
        (OFFICE, date(2026, 11, 30), 25, date(2027, 1, 6)),  # whole weeks plus holidays
        (OFFICE, date(2027, 1, 6), -25, date(2026, 11, 30)),
        # From a non-workday the count starts at the next (or previous) workday.
        (OFFICE, date(2026, 12, 26), 1, date(2026, 12, 28)),
        (OFFICE, date(2026, 12, 26), -1, date(2026, 12, 24)),
        (OFFICE, date(2026, 12, 25), 1, date(2026, 12, 28)),
        (OFFICE, date(2026, 12, 25), -1, date(2026, 12, 24)),
        # Zero moves nowhere, even from a non-workday.
        (OFFICE, date(2026, 12, 26), 0, date(2026, 12, 26)),
        (OFFICE, date(2026, 12, 24), 0, date(2026, 12, 24)),
        (FACTORY6, date(2026, 12, 24), 1, date(2026, 12, 26)),  # Saturday counts
        (FACTORY6, date(2026, 12, 26), 1, date(2026, 12, 28)),
        (FACTORY6, date(2026, 12, 31), 1, date(2027, 1, 2)),
        (FACTORY6, date(2026, 12, 28), -2, date(2026, 12, 24)),
        (FACTORY6, date(2026, 12, 27), 0, date(2026, 12, 27)),
    ],
)
def test_add_workdays(calendar: WorkCalendar, day: date, n: int, expected: date) -> None:
    assert calendar.add_workdays(day, n) == expected


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (date(2026, 12, 24), date(2026, 12, 28), 1),
        (date(2026, 12, 28), date(2026, 12, 24), -1),
        (date(2026, 12, 18), date(2027, 1, 4), 9),
        (date(2027, 1, 4), date(2026, 12, 18), -9),
        (date(2026, 12, 25), date(2026, 12, 28), 1),
        (date(2026, 12, 26), date(2026, 12, 27), 0),
        (date(2026, 12, 18), date(2026, 12, 19), 0),
        (date(2026, 12, 24), date(2026, 12, 24), 0),
        (date(2026, 11, 30), date(2027, 1, 6), 25),
    ],
)
def test_workdays_between_counts_the_half_open_interval(
    start: date, end: date, expected: int
) -> None:
    assert OFFICE.workdays_between(start, end) == expected


@pytest.mark.parametrize(
    ("day", "forward", "back"),
    [
        (date(2026, 12, 26), date(2026, 12, 28), date(2026, 12, 24)),  # Saturday
        (date(2026, 12, 25), date(2026, 12, 28), date(2026, 12, 24)),  # holiday
        (date(2027, 1, 1), date(2027, 1, 4), date(2026, 12, 31)),  # holiday, then weekend
        (date(2027, 1, 3), date(2027, 1, 4), date(2026, 12, 31)),
        (date(2026, 12, 24), date(2026, 12, 24), date(2026, 12, 24)),  # already a workday
    ],
)
def test_roll_to_a_workday(day: date, forward: date, back: date) -> None:
    assert OFFICE.roll_forward(day) == forward
    assert OFFICE.roll_back(day) == back


def test_from_policy_keeps_workdays_and_holidays() -> None:
    policy = CalendarPolicy(
        name="Alpha factory (synthetic)",
        workdays=frozenset({0, 1, 2, 3, 4, 5}),
        holidays=frozenset({date(2026, 12, 25)}),
    )
    calendar = WorkCalendar.from_policy(policy)
    assert calendar.name == "Alpha factory (synthetic)"
    assert calendar.workdays_per_week == 6
    assert calendar.add_workdays(date(2026, 12, 24), 1) == date(2026, 12, 26)


def test_a_calendar_without_workdays_is_an_error() -> None:
    with pytest.raises(ValidationError, match="at least one working day"):
        CalendarPolicy(name="empty", workdays=frozenset())
    # A policy built without validation still cannot produce a calendar.
    unchecked = CalendarPolicy.model_construct(name="empty", workdays=frozenset())
    with pytest.raises(CalendarError, match="no working days"):
        WorkCalendar.from_policy(unchecked)
    with pytest.raises(CalendarError, match="no working days"):
        WorkCalendar(name="empty", workdays=frozenset())


def test_weekday_numbers_outside_monday_to_sunday_are_an_error() -> None:
    with pytest.raises(CalendarError, match="0 for Monday to 6 for Sunday"):
        WorkCalendar(name="bad", workdays=frozenset({0, 7}))


def test_dates_beyond_the_supported_range_are_an_error() -> None:
    with pytest.raises(CalendarError, match="outside the supported date range"):
        OFFICE.add_workdays(date(9999, 12, 30), 5)
    with pytest.raises(CalendarError, match="outside the supported date range"):
        OFFICE.add_workdays(date(1, 1, 3), -5)
