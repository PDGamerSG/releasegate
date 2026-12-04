"""Lead times in weeks: calendar weeks, working weeks, fractions and the missing basis.

Dates are hand-checked against the 2026-27 year end: Christmas and New Year's Day are
Fridays, and the office calendar also closes on Tuesday 26 January 2027.
"""

from datetime import date
from decimal import Decimal

import pytest

from releasegate_core.enums import Role, WeekType
from releasegate_core.evidence import Handoff
from releasegate_schedule.calendars import BasisNeeded, CalendarError, WorkCalendar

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
CAL, WORK = WeekType.CALENDAR, WeekType.WORKING


@pytest.mark.parametrize(
    ("calendar", "end", "weeks", "week_type", "expected"),
    [
        # Two working weeks are ten workdays; both year-end holidays are skipped.
        (OFFICE, date(2027, 1, 11), 2, WORK, date(2026, 12, 24)),
        # Two calendar weeks are fourteen days, holidays or not.
        (OFFICE, date(2027, 1, 11), 2, CAL, date(2026, 12, 28)),
        # A Sunday end rolls back to Friday before counting, so the release is earlier.
        (OFFICE, date(2027, 1, 10), 1, WORK, date(2026, 12, 31)),
        (OFFICE, date(2027, 1, 10), 1, CAL, date(2027, 1, 3)),
        # A six-day factory week is six workdays, Saturdays included.
        (FACTORY6, date(2027, 1, 4), 1, WORK, date(2026, 12, 26)),
        (FACTORY6, date(2027, 1, 4), 1, CAL, date(2026, 12, 28)),
        # Zero working weeks still lands on a workday: the last one on or before the end.
        (OFFICE, date(2027, 1, 3), 0, WORK, date(2026, 12, 31)),
        (OFFICE, date(2027, 1, 3), 0, CAL, date(2027, 1, 3)),
        # Fractions round up to a whole day: 2.5 workdays become 3, 3.5 days become 4.
        (OFFICE, date(2027, 1, 11), Decimal("0.5"), WORK, date(2027, 1, 6)),
        (OFFICE, date(2027, 1, 11), Decimal("0.5"), CAL, date(2027, 1, 7)),
        (OFFICE, date(2027, 1, 11), Decimal("0.1"), CAL, date(2027, 1, 10)),
    ],
)
def test_subtract_weeks(
    calendar: WorkCalendar, end: date, weeks: Decimal | int, week_type: WeekType, expected: date
) -> None:
    assert calendar.subtract_weeks(end, weeks, week_type) == expected


@pytest.mark.parametrize(
    ("calendar", "start", "weeks", "week_type", "expected"),
    [
        (OFFICE, date(2026, 12, 24), 2, WORK, date(2027, 1, 11)),
        (OFFICE, date(2026, 12, 24), 2, CAL, date(2027, 1, 7)),
        # A Saturday start rolls forward to Monday before counting, so it finishes later.
        (OFFICE, date(2026, 12, 26), 1, WORK, date(2027, 1, 5)),
        (OFFICE, date(2026, 12, 26), 1, CAL, date(2027, 1, 2)),
        (FACTORY6, date(2026, 12, 21), 1, WORK, date(2026, 12, 29)),
        (OFFICE, date(2026, 12, 25), 0, WORK, date(2026, 12, 28)),
        (OFFICE, date(2027, 1, 4), Decimal("2.5"), CAL, date(2027, 1, 22)),
        (OFFICE, date(2027, 1, 4), Decimal("0.5"), WORK, date(2027, 1, 7)),
    ],
)
def test_add_weeks(
    calendar: WorkCalendar, start: date, weeks: Decimal | int, week_type: WeekType, expected: date
) -> None:
    assert calendar.add_weeks(start, weeks, week_type) == expected


def test_a_long_fractional_lead_time_rounds_up_to_whole_workdays() -> None:
    # 38.5 working weeks on a five-day calendar are 192.5 workdays, counted as 193.
    release = OFFICE.subtract_weeks(date(2027, 12, 1), Decimal("38.5"), WORK)
    assert isinstance(release, date)
    assert OFFICE.workdays_between(release, date(2027, 12, 1)) == 193


@pytest.mark.parametrize("week_type", [None, WeekType.UNSTATED])
def test_an_unstated_week_type_needs_a_basis_and_never_a_date(week_type: WeekType | None) -> None:
    for result in (
        OFFICE.subtract_weeks(date(2027, 6, 1), 40, week_type),
        OFFICE.add_weeks(date(2027, 6, 1), Decimal("38.5"), week_type),
    ):
        assert isinstance(result, BasisNeeded)
        assert result.field == "week_type"
        assert "calendar weeks or working weeks" in result.question


def test_basis_needed_names_the_question_for_a_handoff() -> None:
    result = OFFICE.subtract_weeks(date(2027, 6, 1), 40, None)
    assert isinstance(result, BasisNeeded)
    assert "40 weeks" in result.question
    handoff = result.handoff(Role.BUYER)
    assert handoff == Handoff(
        role=Role.BUYER,
        reason=result.reason,
        evidence_needed=result.evidence_needed,
        question=result.question,
    )


@pytest.mark.parametrize("weeks", [-1, Decimal("-0.5"), Decimal("NaN"), Decimal("Infinity")])
def test_negative_or_non_finite_weeks_are_an_error(weeks: Decimal | int) -> None:
    for week_type in (CAL, WORK, None):
        with pytest.raises(CalendarError, match="lead time"):
            OFFICE.subtract_weeks(date(2027, 6, 1), weeks, week_type)
        with pytest.raises(CalendarError, match="lead time"):
            OFFICE.add_weeks(date(2027, 6, 1), weeks, week_type)
