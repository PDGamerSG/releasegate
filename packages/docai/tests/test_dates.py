from __future__ import annotations

from datetime import date

import pytest

from releasegate_docai.dates import find_dates, written_date


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-05-11", date(2026, 5, 11)),
        ("16/03/2026", date(2026, 3, 16)),
        ("03/16/2026", date(2026, 3, 16)),
        ("04.04.2026", date(2026, 4, 4)),
        ("16 Mar 2026", date(2026, 3, 16)),
        ("16-Mar-2026", date(2026, 3, 16)),
        ("May 26, 2026", date(2026, 5, 26)),
        ("Sept. 1 2026", date(2026, 9, 1)),
        ("  June 14, 2027 ", date(2027, 6, 14)),
    ],
)
def test_printed_dates_are_read(text: str, expected: date) -> None:
    assert written_date(text) == expected


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("03/04/2026", "ambiguous"),
        ("2026-02-30", "not a calendar date"),
        ("31 Smarch 2026", "unknown month name"),
        ("next Tuesday", "not a date"),
    ],
)
def test_unreadable_dates_say_why(text: str, reason: str) -> None:
    result = written_date(text)
    assert isinstance(result, str)
    assert result.startswith(reason)


def test_dates_are_found_inside_text_as_printed() -> None:
    text = "Order No. PO-BETA-2001 Amendment No. 00 Dated May 26, 2026, signed 2026-05-27."
    assert find_dates(text) == [
        ("May 26, 2026", date(2026, 5, 26)),
        ("2026-05-27", date(2026, 5, 27)),
    ]


def test_a_date_inside_an_identifier_is_not_a_date() -> None:
    assert find_dates("Drawing E-2026-05-11-A") == []
