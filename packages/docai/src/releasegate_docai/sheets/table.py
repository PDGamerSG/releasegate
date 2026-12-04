"""Header detection and typed reading of spreadsheet rows.

Real registers rarely start at row 1: a title, a project line and a synthetic-data notice
often sit above the header. :func:`find_table` finds the header row, normalizes its labels
and exposes each data row as a mapping from label to cell.

The ``read_*`` functions turn a cell into a :class:`~releasegate_core.records.Grounded`
value that cites the cell, or into an :class:`~releasegate_core.records.ExtractionIssue`
that names it. A blank cell is ``None``: it is never read as zero, ``False`` or a date. A
cell that could mean two things (``03/04/2026``, ``38-44`` for one number) is an issue,
never a guess.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from releasegate_core.records import ExtractionIssue, Grounded
from releasegate_docai.sheets.model import Cell, CellKind, Sheet

MIN_HEADER_LABELS = 2
"""A header row has at least this many text labels."""

_TRUE = frozenset({"y", "yes", "true", "x", "✓", "✔", "1"})
_FALSE = frozenset({"n", "no", "false", "0", "-", "\u2013"})
_MONTHS = {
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
_ISO_DATE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_SLASH_DATE = re.compile(r"^(\d{1,2})[/.](\d{1,2})[/.](\d{4})$")
_DAY_MONTH_YEAR = re.compile(r"^(\d{1,2})[ -]([A-Za-z]{3,9})\.?[ ,-]*(\d{4})$")
_MONTH_DAY_YEAR = re.compile(r"^([A-Za-z]{3,9})\.? (\d{1,2}),? (\d{4})$")
_NUMBER = re.compile(r"^[-+]?\d+(?:\.\d+)?$")


def normalize_header(text: str) -> str:
    """Lower case words and digits only: ``"Lead time (working days)"`` gives
    ``"lead time working days"``, ``"Submittal no."`` gives ``"submittal no"``."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower().replace("&", " and ")))


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SheetRow(_Model):
    """One data row, keyed by normalized header label."""

    row: Annotated[int, Field(ge=1)]
    cells: dict[str, Cell]

    def get(self, *labels: str) -> Cell | None:
        """The first non-blank cell under any of ``labels`` (normalized), or ``None``."""
        for label in labels:
            cell = self.cells.get(normalize_header(label))
            if cell is not None and not cell.is_blank:
                return cell
        return None

    @property
    def is_blank(self) -> bool:
        return all(cell.is_blank for cell in self.cells.values())


class SheetTable(_Model):
    """A header row and the data rows under it, up to the first fully blank row."""

    sheet: str
    header_row: Annotated[int, Field(ge=1)]
    headers: dict[str, Cell]
    """Normalized label to the header cell that prints it."""
    rows: list[SheetRow]
    duplicate_headers: list[str] = Field(default_factory=list[str])
    """Labels printed in more than one column; only the first column is used."""

    def has(self, *labels: str) -> bool:
        return all(normalize_header(label) in self.headers for label in labels)


def _header_score(cells: Sequence[Cell], expected: frozenset[str]) -> int:
    labels = [normalize_header(c.text) for c in cells if c.kind is CellKind.TEXT and c.text]
    if len(labels) < MIN_HEADER_LABELS:
        return 0
    if expected:
        return sum(1 for label in labels if label in expected)
    return len(labels)


def find_header_row(
    sheet: Sheet, expected: Iterable[str] = (), *, search_rows: int = 30
) -> int | None:
    """The row that holds the table's column labels, or ``None`` when there is none.

    With ``expected`` labels, the row matching most of them wins (at least two). Without
    them, the first row with at least two text labels that is followed by a non-blank row
    wins, which skips one-cell title rows.
    """
    wanted = frozenset(normalize_header(label) for label in expected)
    best_row, best_score = None, 0
    last = min(sheet.max_row, search_rows)
    for number in range(1, last + 1):
        score = _header_score(sheet.row(number), wanted)
        if wanted:
            if score >= MIN_HEADER_LABELS and score > best_score:
                best_row, best_score = number, score
        elif score >= MIN_HEADER_LABELS and number < sheet.max_row:
            following = sheet.row(number + 1)
            if any(not c.is_blank for c in following):
                return number
    return best_row


def find_table(sheet: Sheet, expected: Iterable[str] = ()) -> SheetTable | None:
    """The table on ``sheet``: its header row and data rows. ``None`` if no header."""
    header_row = find_header_row(sheet, expected)
    if header_row is None:
        return None
    headers: dict[str, Cell] = {}
    duplicates: list[str] = []
    for cell in sheet.row(header_row):
        label = normalize_header(cell.text)
        if not label:
            continue
        if label in headers:
            duplicates.append(label)
            continue
        headers[label] = cell
    rows: list[SheetRow] = []
    for number in range(header_row + 1, sheet.max_row + 1):
        cells = {label: sheet.cell(number, head.column) for label, head in headers.items()}
        row = SheetRow(row=number, cells=cells)
        if row.is_blank:
            break
        rows.append(row)
    return SheetTable(
        sheet=sheet.name,
        header_row=header_row,
        headers=headers,
        rows=rows,
        duplicate_headers=duplicates,
    )


def _issue(cell: Cell, field: str, reason: str, detail: str) -> ExtractionIssue:
    return ExtractionIssue(
        doc_id=cell.doc_id, field=field, reason=reason, detail=f"{cell.label}: {detail}"
    )


def _readable(cell: Cell | None, field: str) -> Cell | ExtractionIssue | None:
    if cell is None or cell.is_blank or not cell.text.strip():
        return None
    if cell.kind is CellKind.FORMULA:
        return _issue(cell, field, "unreadable", "formula with no calculated value")
    if cell.kind is CellKind.ERROR:
        return _issue(cell, field, "unreadable", f"spreadsheet error {cell.text}")
    return cell


def read_text(cell: Cell | None, field: str) -> Grounded[str] | ExtractionIssue | None:
    """The displayed text of a cell, trimmed."""
    usable = _readable(cell, field)
    if not isinstance(usable, Cell):
        return usable
    return Grounded[str](value=usable.text.strip(), evidence=usable.evidence())


def read_decimal(
    cell: Cell | None, field: str, *, unit: str | None = None
) -> Grounded[Decimal] | ExtractionIssue | None:
    """A number, allowing thousands separators, a currency symbol or code, and a trailing
    unit word. Ranges and several numbers in one cell are ambiguous."""
    usable = _readable(cell, field)
    if not isinstance(usable, Cell):
        return usable
    if usable.kind is CellKind.NUMBER and isinstance(usable.value, int | float):
        return Grounded[Decimal](
            value=Decimal(str(usable.value)), unit=unit, evidence=usable.evidence()
        )
    text = usable.text.strip()
    cleaned = re.sub(r"^(?:usd|us\$|\$|€|£|inr|₹)\s*", "", text, flags=re.I)
    cleaned = re.sub(r"\s*(?:usd|dollars|weeks?|days?|wks?)\.?$", "", cleaned, flags=re.I)
    numbers = re.findall(r"\d[\d,]*(?:\.\d+)?", cleaned)
    if len(numbers) != 1:
        reason = "ambiguous" if len(numbers) > 1 else "not_a_number"
        return _issue(usable, field, reason, f"{text!r} is not one number")
    candidate = cleaned.replace(",", "")
    if not _NUMBER.match(candidate):
        return _issue(usable, field, "not_a_number", f"{text!r} is not a plain number")
    try:
        value = Decimal(candidate)
    except InvalidOperation:
        return _issue(usable, field, "not_a_number", f"{text!r} is not a number")
    return Grounded[Decimal](value=value, unit=unit, evidence=usable.evidence())


def read_int(
    cell: Cell | None, field: str, *, unit: str | None = None
) -> Grounded[int] | ExtractionIssue | None:
    """A whole number. A fractional value is an issue, never rounded."""
    number = read_decimal(cell, field, unit=unit)
    if not isinstance(number, Grounded):
        return number
    if number.value != number.value.to_integral_value():
        assert cell is not None
        return _issue(cell, field, "not_a_whole_number", f"{cell.text!r} is not whole")
    return Grounded[int](value=int(number.value), unit=unit, evidence=number.evidence)


def _written_date(text: str) -> date | str:
    """A date from text, or the reason it is not one."""
    if match := _ISO_DATE.match(text):
        year, month, day = (int(g) for g in match.groups())
        return _safe_date(year, month, day)
    if match := _SLASH_DATE.match(text):
        first, second, year = (int(g) for g in match.groups())
        if first <= 12 and second <= 12 and first != second:
            return "ambiguous: day and month could be swapped"
        if first > 12:
            return _safe_date(year, second, first)
        return _safe_date(year, first, second)
    if match := _DAY_MONTH_YEAR.match(text):
        day, month_name, year = match.groups()
        month = _MONTHS.get(month_name.lower())
        return _safe_date(int(year), month, int(day)) if month else "unknown month name"
    if match := _MONTH_DAY_YEAR.match(text):
        month_name, day, year = match.groups()
        month = _MONTHS.get(month_name.lower())
        return _safe_date(int(year), month, int(day)) if month else "unknown month name"
    return "not a date"


def _safe_date(year: int, month: int, day: int) -> date | str:
    try:
        return date(year, month, day)
    except ValueError:
        return "not a calendar date"


def read_date(cell: Cell | None, field: str) -> Grounded[date] | ExtractionIssue | None:
    """A real date cell, an ISO date, or an unambiguous written date.

    ``03/04/2026`` could be March or April, so it is an issue. ``16/03/2026`` and
    ``03/16/2026`` are unambiguous and read.
    """
    usable = _readable(cell, field)
    if not isinstance(usable, Cell):
        return usable
    if usable.kind is CellKind.DATE and isinstance(usable.value, date):
        value = usable.value.date() if isinstance(usable.value, datetime) else usable.value
        return Grounded[date](value=value, evidence=usable.evidence())
    parsed = _written_date(usable.text.strip())
    if isinstance(parsed, str):
        reason = "ambiguous" if parsed.startswith("ambiguous") else "not_a_date"
        return _issue(usable, field, reason, f"{usable.text.strip()!r}: {parsed}")
    return Grounded[date](value=parsed, evidence=usable.evidence())


def read_bool(cell: Cell | None, field: str) -> Grounded[bool] | ExtractionIssue | None:
    """Yes or no: Y/N, yes/no, true/false, x or a tick. Blank is ``None``, not ``False``."""
    usable = _readable(cell, field)
    if not isinstance(usable, Cell):
        return usable
    if usable.kind is CellKind.BOOLEAN and isinstance(usable.value, bool):
        return Grounded[bool](value=usable.value, evidence=usable.evidence())
    word = usable.text.strip().lower()
    if word in _TRUE:
        return Grounded[bool](value=True, evidence=usable.evidence())
    if word in _FALSE:
        return Grounded[bool](value=False, evidence=usable.evidence())
    return _issue(usable, field, "ambiguous", f"{usable.text.strip()!r} is not yes or no")
