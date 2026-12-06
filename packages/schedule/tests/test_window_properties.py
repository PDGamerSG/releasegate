"""Property tests for the release window over drawn quotes and ROS dates (Alpha policy)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from releasegate_core.enums import ClockBasis, EnvelopeStatus, WeekType
from releasegate_core.release_window import ReleaseWindowResult
from releasegate_schedule.calendars import WorkCalendar
from releasegate_schedule.window import compute_release_window

from .conftest import ALPHA_POLICY, AS_OF, quote, records

FACTORY = WorkCalendar.from_policy(ALPHA_POLICY.window.factory_calendar)
SITE = WorkCalendar.from_policy(ALPHA_POLICY.window.site_calendar)
TODAY = date(2026, 12, 7)
ROS = st.dates(min_value=date(2027, 1, 1), max_value=date(2029, 12, 31))
WEEKS = st.integers(min_value=1, max_value=80)
TRANSIT = st.integers(min_value=1, max_value=60)
STATED = st.sampled_from([WeekType.CALENDAR, WeekType.WORKING])
BASES = st.sampled_from([ClockBasis.FROM_RELEASE, ClockBasis.FROM_DRAWING_APPROVAL])


@st.composite
def leads(draw: st.DrawFn) -> tuple[str, str]:
    low = draw(WEEKS)
    high = draw(st.integers(min_value=low, max_value=low + 20))
    return str(low), str(high)


def run(
    ros: date, lead: tuple[str, str], week_type: WeekType, transit: int, basis: ClockBasis
) -> ReleaseWindowResult:
    drawn = quote(lead=lead, week_type=week_type, transit=transit, basis=basis)
    envelope = compute_release_window(records(drawn, ros=ros), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.OK
    return ReleaseWindowResult.model_validate(envelope.result)


@settings(max_examples=150, deadline=None)
@given(ROS, leads(), STATED, TRANSIT, BASES)
def test_optimistic_is_never_before_the_conservative_date(
    ros: date, lead: tuple[str, str], week_type: WeekType, transit: int, basis: ClockBasis
) -> None:
    result = run(ros, lead, week_type, transit, basis)
    assert result.latest_release is not None
    assert result.optimistic_release is not None
    assert result.optimistic_release >= result.latest_release
    assert result.optimistic_slack_days is not None
    assert result.slack_days is not None
    assert result.optimistic_slack_days >= result.slack_days


@settings(max_examples=150, deadline=None)
@given(ROS, leads(), STATED, TRANSIT)
def test_slack_is_the_days_from_as_of_and_the_release_is_a_factory_workday(
    ros: date, lead: tuple[str, str], week_type: WeekType, transit: int
) -> None:
    result = run(ros, lead, week_type, transit, ClockBasis.FROM_RELEASE)
    assert result.latest_release is not None
    assert result.slack_days is not None
    assert result.slack_days == (result.latest_release - TODAY).days
    assert FACTORY.is_workday(result.latest_release)
    assert result.latest_arrival is not None
    assert result.latest_ship is not None
    assert SITE.is_workday(result.latest_arrival)
    assert FACTORY.is_workday(result.latest_ship)
    assert result.window_closed is (result.slack_days < 0)


@settings(max_examples=150, deadline=None)
@given(ROS, leads(), STATED, TRANSIT)
def test_the_window_leaves_room_for_buffer_transit_and_the_longest_lead_time(
    ros: date, lead: tuple[str, str], week_type: WeekType, transit: int
) -> None:
    result = run(ros, lead, week_type, transit, ClockBasis.FROM_RELEASE)
    assert result.latest_release is not None
    assert result.latest_ship is not None
    weeks = Decimal(lead[1])
    assert result.latest_ship <= ros - timedelta(days=14 + transit)
    if week_type is WeekType.CALENDAR:
        assert result.latest_release <= result.latest_ship - timedelta(days=int(weeks) * 7)
    else:
        needed = int((weeks * FACTORY.workdays_per_week).to_integral_value(ROUND_CEILING))
        assert FACTORY.workdays_between(result.latest_release, result.latest_ship) >= needed


@settings(max_examples=150, deadline=None)
@given(ROS, ROS, leads(), STATED, TRANSIT, BASES)
def test_slack_never_falls_when_ros_moves_later(
    first: date,
    second: date,
    lead: tuple[str, str],
    week_type: WeekType,
    transit: int,
    basis: ClockBasis,
) -> None:
    early, late = sorted((first, second))
    a = run(early, lead, week_type, transit, basis)
    b = run(late, lead, week_type, transit, basis)
    assert a.slack_days is not None
    assert b.slack_days is not None
    assert a.slack_days <= b.slack_days


@settings(max_examples=100, deadline=None)
@given(ROS, st.integers(min_value=1, max_value=60), st.integers(min_value=0, max_value=20), STATED)
def test_a_longer_lead_time_never_gives_a_later_release(
    ros: date, weeks: int, extra: int, week_type: WeekType
) -> None:
    short = run(ros, (str(weeks), str(weeks)), week_type, 10, ClockBasis.FROM_RELEASE)
    long = run(ros, (str(weeks), str(weeks + extra)), week_type, 10, ClockBasis.FROM_RELEASE)
    assert short.latest_release is not None
    assert long.latest_release is not None
    assert long.latest_release <= short.latest_release


def test_as_of_is_the_alpha_monday() -> None:
    assert AS_OF.astimezone(ALPHA_POLICY.zone).date() == TODAY
