"""Cells are quoted as Excel displays them, for the formats construction logs use."""

from __future__ import annotations

from datetime import date, datetime, time

import pytest

from releasegate_docai.sheets.numfmt import display_text, general

ACCOUNTING = '_($* #,##0.00_);_($* (#,##0.00);_($* "-"??_);_(@_)'


@pytest.mark.parametrize(
    ("value", "number_format", "shown"),
    [
        (220, "General", "220"),
        (8.0, "General", "8"),
        (0.1 + 0.2, "General", "0.3"),
        (1e-7, "General", "0.0000001"),
        (-42.5, "General", "-42.5"),
        (5000000, "#,##0", "5,000,000"),
        (999, "#,##0", "999"),
        (1234.5, "#,##0.00", "1,234.50"),
        (2.5, "0", "3"),
        (1234.5, "0", "1235"),
        (-1234, "#,##0", "-1,234"),
        (-1234, "#,##0;(#,##0)", "(1,234)"),
        (0, '#,##0;(#,##0);"-"', "-"),
        (7, "000", "007"),
        (0.5, "#.00", ".50"),
        (0.5, "0.##", "0.5"),
        (3, "0.##", "3."),
        (0.125, "0.0%", "12.5%"),
        (0.4, "0%", "40%"),
        (1234567, "#,##0,", "1,235"),
        (1234567, '"$"#,##0', "$1,234,567"),
        (1234567, "\\$#,##0", "$1,234,567"),
        (1234.5, "[$€-407] #,##0.00", "€ 1,234.50"),
        (1234.5, "#,##0.00 [$EUR]", "1,234.50 EUR"),
        (1500000, '#,##0 "USD"', "1,500,000 USD"),
        (1234.5, ACCOUNTING, "$1,234.50"),
        (-1234.5, ACCOUNTING, "$(1,234.50)"),
        (0, ACCOUNTING, "$-"),
        (1234.5, "[Red]#,##0.00", "1,234.50"),
        (12345.678, "0.00E+00", "12345.678"),
        (0.75, "# ?/?", "0.75"),
        (150, "[>=100]0;0.0", "150"),
        (True, "General", "TRUE"),
        (False, "General", "FALSE"),
        (None, "General", ""),
        ("Until revoked", "yyyy-mm-dd", "Until revoked"),
        ("26 23 00", "@", "26 23 00"),
    ],
)
def test_numbers_and_text_display_as_in_excel(
    value: object, number_format: str, shown: str
) -> None:
    assert display_text(value, number_format) == shown


MARCH_16 = date(2026, 3, 16)
AFTERNOON = datetime(2026, 3, 16, 14, 5, 9)


@pytest.mark.parametrize(
    ("value", "number_format", "shown"),
    [
        (MARCH_16, "yyyy-mm-dd", "2026-03-16"),
        (MARCH_16, "mm-dd-yy", "03-16-26"),
        (MARCH_16, "m/d/yyyy", "3/16/2026"),
        (MARCH_16, "dd/mm/yyyy", "16/03/2026"),
        (MARCH_16, "d-mmm-yy", "16-Mar-26"),
        (MARCH_16, "d mmmm yyyy", "16 March 2026"),
        (MARCH_16, "mmmm d, yyyy", "March 16, 2026"),
        (MARCH_16, "dddd, mmmm dd, yyyy", "Monday, March 16, 2026"),
        (MARCH_16, "ddd d mmm", "Mon 16 Mar"),
        (MARCH_16, "mmmmm", "M"),
        (MARCH_16, "[$-409]mmmm d, yyyy;@", "March 16, 2026"),
        (MARCH_16, "yyyy\\-mm\\-dd", "2026-03-16"),
        (MARCH_16, "General", "2026-03-16"),
        (AFTERNOON, "yyyy-mm-dd h:mm:ss", "2026-03-16 14:05:09"),
        (AFTERNOON, "m/d/yyyy h:mm AM/PM", "3/16/2026 2:05 PM"),
        (AFTERNOON, "h:mm a/p", "2:05 p"),
        (AFTERNOON, "dd.mm.yyyy hh:mm", "16.03.2026 14:05"),
        (time(9, 30), "h:mm", "9:30"),
        (time(9, 30), "hh:mm:ss", "09:30:00"),
    ],
)
def test_dates_display_as_in_excel(value: date | time, number_format: str, shown: str) -> None:
    assert display_text(value, number_format) == shown


def test_general_never_shows_float_noise() -> None:
    assert general(1 / 3) == "0.333333333333333"
    assert general(10**12) == "1000000000000"
