"""Property tests for calendar arithmetic over drawn calendars, dates and offsets.

The fast paths in ``WorkCalendar`` (whole-week jumps, holiday bisection) are checked
against plain day-by-day counting, and the week conversions against the invariants the
release window relies on.
"""

from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from hypothesis import given
from hypothesis import strategies as st

from releasegate_core.enums import WeekType
from releasegate_schedule.calendars import BasisNeeded, WorkCalendar

ONE_DAY = timedelta(days=1)
DAYS = st.dates(min_value=date(2026, 1, 1), max_value=date(2028, 12, 31))
OFFSETS = st.integers(min_value=-400, max_value=400)
WEEKS = st.decimals(min_value=0, max_value=80, places=2, allow_nan=False, allow_infinity=False)
WHOLE_WEEKS = st.integers(min_value=0, max_value=80)
STATED = st.sampled_from([WeekType.CALENDAR, WeekType.WORKING])


@st.composite
def calendars(draw: st.DrawFn, *, holidays: bool = True) -> WorkCalendar:
    workdays = draw(st.frozensets(st.integers(min_value=0, max_value=6), min_size=1))
    closed = (
        draw(st.frozensets(st.dates(date(2025, 6, 1), date(2029, 6, 30)), max_size=80))
        if holidays
        else frozenset[date]()
    )
    return WorkCalendar(name="drawn", workdays=workdays, holidays=closed)


def naive_add(calendar: WorkCalendar, day: date, n: int) -> date:
    step = ONE_DAY if n > 0 else -ONE_DAY
    remaining = abs(n)
    while remaining:
        day += step
        if calendar.is_workday(day):
            remaining -= 1
    return day


def naive_between(calendar: WorkCalendar, start: date, end: date) -> int:
    low, high = sorted((start, end))
    span = (low + ONE_DAY * i for i in range(1, (high - low).days + 1))
    count = sum(1 for day in span if calendar.is_workday(day))
    return count if end >= start else -count


def as_date(result: date | BasisNeeded) -> date:
    assert isinstance(result, date)
    return result


# Working days


@given(calendars(), DAYS, OFFSETS)
def test_add_workdays_matches_day_by_day_counting(
    calendar: WorkCalendar, day: date, n: int
) -> None:
    assert calendar.add_workdays(day, n) == naive_add(calendar, day, n)


@given(calendars(), DAYS, DAYS)
def test_workdays_between_matches_day_by_day_counting(
    calendar: WorkCalendar, start: date, end: date
) -> None:
    assert calendar.workdays_between(start, end) == naive_between(calendar, start, end)


@given(calendars(), DAYS, OFFSETS)
def test_adding_then_subtracting_is_identity_on_workdays(
    calendar: WorkCalendar, day: date, n: int
) -> None:
    workday = calendar.roll_forward(day)
    assert calendar.add_workdays(calendar.add_workdays(workday, n), -n) == workday
    assert calendar.workdays_between(workday, calendar.add_workdays(workday, n)) == n


@given(calendars(), DAYS, OFFSETS, OFFSETS)
def test_add_workdays_is_strictly_monotonic_in_n(
    calendar: WorkCalendar, day: date, a: int, b: int
) -> None:
    low, high = sorted((a, b))
    if low < high:
        assert calendar.add_workdays(day, low) < calendar.add_workdays(day, high)


@given(calendars(), DAYS, DAYS, OFFSETS)
def test_add_workdays_is_monotonic_in_the_start(
    calendar: WorkCalendar, a: date, b: date, n: int
) -> None:
    early, late = sorted((a, b))
    assert calendar.add_workdays(early, n) <= calendar.add_workdays(late, n)


@given(calendars(), DAYS, OFFSETS.filter(bool))
def test_nonzero_offsets_land_on_workdays(calendar: WorkCalendar, day: date, n: int) -> None:
    assert calendar.is_workday(calendar.add_workdays(day, n))


@given(calendars(), DAYS, DAYS, DAYS)
def test_workdays_between_is_additive(calendar: WorkCalendar, a: date, b: date, c: date) -> None:
    between = calendar.workdays_between
    assert between(a, b) + between(b, c) == between(a, c)
    assert between(a, b) == -between(b, a)


@given(calendars(), DAYS)
def test_rolls_reach_the_nearest_workday(calendar: WorkCalendar, day: date) -> None:
    forward, back = calendar.roll_forward(day), calendar.roll_back(day)
    assert calendar.is_workday(forward)
    assert calendar.is_workday(back)
    assert back <= day <= forward
    assert calendar.workdays_between(day, forward) == (0 if forward == day else 1)
    assert calendar.workdays_between(back, day) == 0


# Weeks


@given(calendars(), DAYS, WEEKS)
def test_working_week_offsets_never_land_on_a_non_workday(
    calendar: WorkCalendar, day: date, weeks: Decimal
) -> None:
    assert calendar.is_workday(as_date(calendar.add_weeks(day, weeks, WeekType.WORKING)))
    assert calendar.is_workday(as_date(calendar.subtract_weeks(day, weeks, WeekType.WORKING)))


@given(calendars(), DAYS, WHOLE_WEEKS)
def test_calendar_weeks_are_exactly_seven_days(
    calendar: WorkCalendar, day: date, weeks: int
) -> None:
    span = timedelta(days=7 * weeks)
    assert calendar.add_weeks(day, weeks, WeekType.CALENDAR) == day + span
    assert calendar.subtract_weeks(day, weeks, WeekType.CALENDAR) == day - span


@given(calendars(), DAYS, WEEKS)
def test_fractional_calendar_weeks_round_up_to_a_whole_day(
    calendar: WorkCalendar, day: date, weeks: Decimal
) -> None:
    days = int((weeks * 7).to_integral_value(rounding=ROUND_CEILING))
    assert calendar.add_weeks(day, weeks, WeekType.CALENDAR) == day + timedelta(days=days)
    assert calendar.subtract_weeks(day, weeks, WeekType.CALENDAR) == day - timedelta(days=days)


@given(calendars(), DAYS, WEEKS)
def test_a_working_week_release_is_the_latest_that_still_finishes_in_time(
    calendar: WorkCalendar, end: date, weeks: Decimal
) -> None:
    release = as_date(calendar.subtract_weeks(end, weeks, WeekType.WORKING))
    assert as_date(calendar.add_weeks(release, weeks, WeekType.WORKING)) <= end
    one_day_later = calendar.add_workdays(release, 1)
    assert as_date(calendar.add_weeks(one_day_later, weeks, WeekType.WORKING)) > end


@given(calendars(), DAYS, WEEKS, WEEKS, STATED)
def test_a_longer_lead_time_never_gives_a_later_release_or_an_earlier_finish(
    calendar: WorkCalendar, day: date, a: Decimal, b: Decimal, week_type: WeekType
) -> None:
    short, long = sorted((a, b))
    assert as_date(calendar.subtract_weeks(day, long, week_type)) <= as_date(
        calendar.subtract_weeks(day, short, week_type)
    )
    assert as_date(calendar.add_weeks(day, short, week_type)) <= as_date(
        calendar.add_weeks(day, long, week_type)
    )


@given(calendars(holidays=False), DAYS, WHOLE_WEEKS)
def test_without_holidays_working_weeks_from_a_workday_are_calendar_weeks(
    calendar: WorkCalendar, day: date, weeks: int
) -> None:
    workday = calendar.roll_forward(day)
    for week_type in (WeekType.WORKING, WeekType.CALENDAR):
        assert calendar.add_weeks(workday, weeks, week_type) == workday + timedelta(weeks=weeks)
        assert calendar.subtract_weeks(workday, weeks, week_type) == workday - timedelta(
            weeks=weeks
        )


@given(calendars(), DAYS, WEEKS, st.sampled_from([None, WeekType.UNSTATED]))
def test_an_unstated_week_type_never_gives_a_date(
    calendar: WorkCalendar, day: date, weeks: Decimal, week_type: WeekType | None
) -> None:
    for result in (
        calendar.add_weeks(day, weeks, week_type),
        calendar.subtract_weeks(day, weeks, week_type),
    ):
        assert isinstance(result, BasisNeeded)
        assert result.field == "week_type"
