"""Dates as documents print them, read without guessing.

Shared by the spreadsheet reader and the document extractors, so ``16 Mar 2026`` means the
same day in a workbook cell and on a purchase order. A date whose day and month could be
swapped (``03/04/2026``) is never read: picking one would move a deadline by a month.
"""

from __future__ import annotations

import re
from datetime import date

MONTHS: dict[str, int] = {
    name: number
    for number, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for name in names
}
_MONTH_NAME = r"[A-Za-z]{3,9}"
_ISO = r"(\d{4})-(\d{1,2})-(\d{1,2})"
_SLASH = r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})"
_DAY_MONTH_YEAR = rf"(\d{{1,2}})[ -]({_MONTH_NAME})\.?[ ,-]*(\d{{4}})"
_MONTH_DAY_YEAR = rf"({_MONTH_NAME})\.? (\d{{1,2}}),? (\d{{4}})"

_ISO_DATE = re.compile(rf"^{_ISO}$")
_SLASH_DATE = re.compile(rf"^{_SLASH}$")
_DMY_DATE = re.compile(rf"^{_DAY_MONTH_YEAR}$")
_MDY_DATE = re.compile(rf"^{_MONTH_DAY_YEAR}$")
_ANY_DATE = re.compile(
    rf"(?<![\w-])(?:{_ISO}|{_SLASH}|{_DAY_MONTH_YEAR}|{_MONTH_DAY_YEAR})(?![\w-])"
)


def _safe_date(year: int, month: int, day: int) -> date | str:
    try:
        return date(year, month, day)
    except ValueError:
        return "not a calendar date"


def _named(day: str, month_name: str, year: str) -> date | str:
    month = MONTHS.get(month_name.lower())
    return _safe_date(int(year), month, int(day)) if month else "unknown month name"


def written_date(text: str) -> date | str:
    """The date ``text`` prints, or the reason it is not one.

    Reads ISO dates (``2026-03-16``), unambiguous day/month numbers (``16/03/2026``,
    ``03/16/2026``) and dates with a month name (``16 Mar 2026``, ``March 16, 2026``).
    """
    value = text.strip()
    if match := _ISO_DATE.match(value):
        year, month, day = (int(g) for g in match.groups())
        return _safe_date(year, month, day)
    if match := _SLASH_DATE.match(value):
        first, second, year = (int(g) for g in match.groups())
        if first <= 12 and second <= 12 and first != second:
            return "ambiguous: day and month could be swapped"
        if first > 12:
            return _safe_date(year, second, first)
        return _safe_date(year, first, second)
    if match := _DMY_DATE.match(value):
        day, month_name, year = match.groups()
        return _named(day, month_name, year)
    if match := _MDY_DATE.match(value):
        month_name, day, year = match.groups()
        return _named(day, month_name, year)
    return "not a date"


def find_dates(text: str) -> list[tuple[str, date | str]]:
    """Every date-shaped span in ``text``, as printed, with its date or the reason it is
    not one, in reading order."""
    return [(m.group(0), written_date(m.group(0))) for m in _ANY_DATE.finditer(text)]


__all__ = ["MONTHS", "find_dates", "written_date"]
