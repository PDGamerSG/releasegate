"""Working-day calendars (SPEC §4.12, §7.1).

A :class:`WorkCalendar` knows which weekdays are worked and which dates are holidays, and
does exact integer date arithmetic on that basis. Every function here is deterministic; no
model is ever asked to count days.

Counting convention, the same as a spreadsheet's ``WORKDAY``: moving ``n`` workdays from a
date never counts the date itself. ``+n`` lands on the n-th workday after it and ``-n`` on
the n-th workday before it, so a Saturday plus one workday is Monday and a Saturday minus
one is Friday. ``workdays_between(a, b)`` counts the workdays in ``(a, b]`` (negated when
``b`` comes first), which makes ``workdays_between(d, add_workdays(d, n)) == n`` whenever
``d`` is a workday.
"""

from __future__ import annotations

import dataclasses
from bisect import bisect_left, bisect_right
from datetime import date, timedelta

from releasegate_core.policy import CalendarPolicy

DAYS_PER_WEEK = 7


class CalendarError(ValueError):
    """A calendar or an offset that date arithmetic cannot use."""


@dataclasses.dataclass(frozen=True, slots=True)
class WorkCalendar:
    """A named set of working weekdays (Monday is 0) and holiday dates."""

    name: str
    workdays: frozenset[int]
    holidays: frozenset[date] = frozenset()
    _closed: tuple[date, ...] = dataclasses.field(init=False, repr=False, compare=False)
    """Holidays that fall on a working weekday, sorted. Only these change any count."""

    def __post_init__(self) -> None:
        if not self.workdays:
            # A calendar with no working days would make every offset loop forever.
            raise CalendarError(f"calendar {self.name!r} has no working days")
        outside = sorted(day for day in self.workdays if not 0 <= day < DAYS_PER_WEEK)
        if outside:
            raise CalendarError(
                f"calendar {self.name!r}: workdays must be 0 for Monday to 6 for Sunday, "
                f"got {outside}"
            )
        closed = tuple(sorted(h for h in self.holidays if h.weekday() in self.workdays))
        object.__setattr__(self, "_closed", closed)

    @classmethod
    def from_policy(cls, policy: CalendarPolicy) -> WorkCalendar:
        """The calendar a project policy names, for example ``window.factory_calendar``."""
        return cls(
            name=policy.name,
            workdays=frozenset(policy.workdays),
            holidays=frozenset(policy.holidays),
        )

    @property
    def workdays_per_week(self) -> int:
        return len(self.workdays)

    def is_workday(self, day: date) -> bool:
        return day.weekday() in self.workdays and day not in self.holidays

    def roll_forward(self, day: date) -> date:
        """``day`` if it is a workday, otherwise the first workday after it."""
        while not self.is_workday(day):
            day = _shift(day, 1)
        return day

    def roll_back(self, day: date) -> date:
        """``day`` if it is a workday, otherwise the last workday before it."""
        while not self.is_workday(day):
            day = _shift(day, -1)
        return day

    def add_workdays(self, day: date, n: int) -> date:
        """The n-th workday after ``day`` (before it when ``n`` is negative).

        ``day`` itself is never counted, so the result is always a workday unless ``n`` is
        zero, which returns ``day`` unchanged. Roll first when a workday is needed.
        """
        if n > 0:
            return self._step_forward(day, n)
        if n < 0:
            return self._step_back(day, -n)
        return day

    def workdays_between(self, start: date, end: date) -> int:
        """Workdays in ``(start, end]``, or minus those in ``(end, start]`` if end is first."""
        if end >= start:
            return self._count_after(start, end)
        return -self._count_after(end, start)

    def _step_forward(self, day: date, n: int) -> date:
        # Any seven consecutive days hold exactly one of each weekday, so whole weeks can be
        # skipped at once; holidays inside the skipped span are then made up one by one.
        weeks, rest = divmod(n - 1, self.workdays_per_week)
        landing = _shift(day, DAYS_PER_WEEK * weeks)
        remaining = rest + 1 + self._closed_in(day, landing, after=True)
        while remaining:
            landing = _shift(landing, 1)
            if self.is_workday(landing):
                remaining -= 1
        return landing

    def _step_back(self, day: date, n: int) -> date:
        weeks, rest = divmod(n - 1, self.workdays_per_week)
        landing = _shift(day, -DAYS_PER_WEEK * weeks)
        remaining = rest + 1 + self._closed_in(landing, day, after=False)
        while remaining:
            landing = _shift(landing, -1)
            if self.is_workday(landing):
                remaining -= 1
        return landing

    def _count_after(self, start: date, end: date) -> int:
        """Workdays in ``(start, end]``, with ``start <= end``."""
        weeks, rest = divmod((end - start).days, DAYS_PER_WEEK)
        first = start.weekday()
        tail = sum(1 for i in range(1, rest + 1) if (first + i) % DAYS_PER_WEEK in self.workdays)
        return weeks * self.workdays_per_week + tail - self._closed_in(start, end, after=True)

    def _closed_in(self, low: date, high: date, *, after: bool) -> int:
        """Holidays on working weekdays in ``(low, high]`` if ``after``, else ``[low, high)``."""
        bisect = bisect_right if after else bisect_left
        return bisect(self._closed, high) - bisect(self._closed, low)


def _shift(day: date, days: int) -> date:
    try:
        return day + timedelta(days=days)
    except OverflowError as exc:
        raise CalendarError(
            f"{day.isoformat()} shifted by {days} days is outside the supported date range"
        ) from exc
