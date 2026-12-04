"""The text a spreadsheet cell displays, from its stored value and number format.

A citation quotes a cell as a person sees it in Excel, so a reviewer can find the quote on
screen: the value limit ``5000000`` with the format ``#,##0`` is quoted as ``5,000,000``
and a date with ``yyyy-mm-dd`` as ``2026-03-16``.

The formats construction logs actually use are rendered: ``General``, fixed decimals,
thousands separators, scaling commas, percent, literal text and currency symbols
(including ``[$€-407]``), separate negative and zero sections, and date and time codes.
Anything else (scientific notation, fractions, conditions, elapsed time, text sections)
falls back to ``General``, so the quote is still the stored value, never an invention.
Excel's locale-dependent built-in formats are rendered from the code openpyxl reports.
"""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal

GENERAL = "General"
SIGNIFICANT_DIGITS = 15
"""Excel keeps 15 significant digits; beyond that a float is binary noise."""

_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_COLORS = {"black", "blue", "cyan", "green", "magenta", "red", "white", "yellow"}
_DIGIT = "0#?"
_DATE_CODES = "ymdhs"

Token = tuple[bool, str]
"""``(is_code, text)``: a format code character, or literal text shown as is."""


def number_to_decimal(value: int | float) -> Decimal:
    """A stored number as an exact decimal, without float noise past 15 digits."""
    if isinstance(value, int):
        return Decimal(value)
    return Decimal(f"{value:.{SIGNIFICANT_DIGITS}g}")


def general(value: int | float) -> str:
    """A number in Excel's ``General`` format: no grouping, no trailing zeros."""
    number = number_to_decimal(value)
    if number == number.to_integral_value():
        return str(number.quantize(Decimal(1)))
    return format(number.normalize(), "f")


def _sections(code: str) -> list[str]:
    """Split a format at unquoted, unbracketed semicolons."""
    sections: list[str] = []
    current: list[str] = []
    quoted = bracket = escaped = False
    for char in code:
        if escaped:
            escaped = False
        elif char == "\\" and not quoted:
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif char == "[" and not quoted:
            bracket = True
        elif char == "]" and not quoted:
            bracket = False
        elif char == ";" and not quoted and not bracket:
            sections.append("".join(current))
            current = []
            continue
        current.append(char)
    sections.append("".join(current))
    return sections


def _tokens(section: str) -> list[Token] | None:
    """Tokens of one section, or ``None`` for a construct that is not rendered."""
    tokens: list[Token] = []
    index = 0
    while index < len(section):
        char = section[index]
        if char == '"':
            end = section.find('"', index + 1)
            end = len(section) if end < 0 else end
            tokens.append((False, section[index + 1 : end]))
            index = end + 1
        elif char == "\\":
            tokens.append((False, section[index + 1 : index + 2]))
            index += 2
        elif char == "_":
            index += 2  # padding the width of the next character: invisible
        elif char == "*":
            index += 2  # repeat-to-fill character: no fixed text
        elif char == "[":
            end = section.find("]", index)
            if end < 0:
                return None
            inner = section[index + 1 : end]
            if inner.startswith("$"):
                symbol = inner[1:].split("-", 1)[0]
                if symbol:
                    tokens.append((False, symbol))
            elif inner.casefold() not in _COLORS and not inner.casefold().startswith("color"):
                return None  # conditions such as [>=100] and elapsed time such as [h]
            index = end + 1
        else:
            tokens.append((True, char))
            index += 1
    return tokens


def _literal(tokens: list[Token]) -> str:
    return "".join(text for _, text in tokens)


def _group(digits: str) -> str:
    head = len(digits) % 3 or 3
    groups = [digits[:head]] + [digits[i : i + 3] for i in range(head, len(digits), 3)]
    return ",".join(groups)


def _render_number(number: Decimal, tokens: list[Token]) -> str | None:
    """Render a non-negative number with one section's tokens."""
    placeholders = [i for i, (code, text) in enumerate(tokens) if code and text in _DIGIT]
    codes = "".join(text for code, text in tokens if code)
    if any(char in codes for char in "Ee/@"):
        return None  # scientific, fractions, text: shown as General
    if not placeholders:
        return None if "%" in codes else _literal(tokens)
    first, last = placeholders[0], placeholders[-1]
    if first > 0 and tokens[first - 1] == (True, "."):
        first -= 1  # ".00" has no integer placeholder
    body = "".join(text for code, text in tokens[first : last + 1] if code)
    tail = tokens[last + 1 :]
    scale = 0
    while tail and tail[0] == (True, ","):
        scale += 1
        tail = tail[1:]
    integer, _, fraction = body.partition(".")
    if "." not in body:
        # A decimal point after the last placeholder ("0.") still prints.
        point = bool(tail and tail[0] == (True, "."))
        tail = tail[1:] if point else tail
    else:
        point = True
    if "%" in codes:
        number *= 100
    number /= Decimal(1000) ** scale
    places = sum(1 for char in fraction if char in _DIGIT)
    rounded = number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    whole, _, decimals = format(rounded, "f").partition(".")
    minimum = fraction.count("0")
    while len(decimals) > minimum and decimals.endswith("0"):
        decimals = decimals[:-1]
    whole = whole.lstrip("0").rjust(integer.count("0"), "0")
    if "," in integer and whole:
        whole = _group(whole)
    text = whole + ("." + decimals if point else "")
    prefix = _literal(tokens[:first])
    suffix = "".join(t for _, t in tail)
    return prefix + text + suffix


def format_number(value: int | float, number_format: str) -> str:
    """The displayed text of a number, ``General`` for anything not rendered."""
    sections = _sections(number_format or GENERAL)
    number = number_to_decimal(value)
    negative = number < 0
    index = 0
    if negative and len(sections) >= 2:
        index = 1
    elif number == 0 and len(sections) >= 3:
        index = 2
    section = sections[index]
    if section.strip().casefold() in {"general", ""}:
        return general(value)
    tokens = _tokens(section)
    rendered = _render_number(abs(number), tokens) if tokens is not None else None
    if rendered is None:
        return general(value)
    if negative and index == 0:
        rendered = "-" + rendered
    return rendered.strip()


def _date_runs(tokens: list[Token]) -> list[Token]:
    """Merge consecutive date-code letters into runs such as ``yyyy`` or ``mm``."""
    runs: list[Token] = []
    for code, text in tokens:
        lowered = text.casefold()
        if code and lowered in _DATE_CODES and runs and runs[-1][0]:
            previous = runs[-1][1]
            if previous.casefold()[0] == lowered:
                runs[-1] = (True, previous + text)
                continue
        runs.append((code, text))
    return runs


def _ampm(tokens: list[Token]) -> tuple[list[Token], bool]:
    """Replace ``AM/PM`` and ``A/P`` with single markers; report whether there was one."""
    merged: list[Token] = []
    found = False
    index = 0
    while index < len(tokens):
        for marker in ("AM/PM", "A/P"):
            window = tokens[index : index + len(marker)]
            text = "".join(t for code, t in window if code)
            if len(window) == len(marker) and text.casefold() == marker.casefold():
                # Excel keeps the case of A/P but always shows AM and PM in capitals.
                merged.append((True, marker if marker == "AM/PM" else text))
                index += len(marker)
                found = True
                break
        else:
            merged.append(tokens[index])
            index += 1
    return merged, found


def _nearest_code(runs: list[Token], index: int, step: int) -> str:
    position = index + step
    while 0 <= position < len(runs):
        code, text = runs[position]
        if code and text.casefold()[0] in _DATE_CODES:
            return text.casefold()[0]
        position += step
    return ""


def _is_minute(runs: list[Token], index: int) -> bool:
    """``m`` means minutes right after an hour code or right before a seconds code."""
    return _nearest_code(runs, index, -1) == "h" or _nearest_code(runs, index, 1) == "s"


def _date_part(moment: datetime, run: str, minute: bool, twelve_hour: bool) -> str:
    letter, width = run.casefold()[0], len(run)
    if letter == "y":
        return f"{moment.year % 100:02d}" if width <= 2 else f"{moment.year:04d}"
    if letter == "m" and minute:
        return f"{moment.minute:0{min(width, 2)}d}"
    if letter == "m":
        name = _MONTHS[moment.month - 1]
        forms = (str(moment.month), f"{moment.month:02d}", name[:3], name, name[0])
        return forms[min(width, 5) - 1]
    if letter == "d":
        name = _DAYS[moment.weekday()]
        return (str(moment.day), f"{moment.day:02d}", name[:3], name)[min(width, 4) - 1]
    if letter == "h":
        hour = (moment.hour % 12 or 12) if twelve_hour else moment.hour
        return f"{hour:0{min(width, 2)}d}"
    return f"{moment.second:0{min(width, 2)}d}"


def format_date(value: date | datetime | time, number_format: str) -> str:
    """The displayed text of a date or time cell."""
    section = _sections(number_format or GENERAL)[0]
    tokens = _tokens(section) if section.strip().casefold() != "general" else None
    codes = "".join(text for code, text in tokens or [] if code).casefold()
    if tokens is None or not any(letter in codes for letter in _DATE_CODES):
        return value.isoformat()
    if isinstance(value, time):
        if any(letter in codes for letter in "yd"):
            return value.isoformat()
        moment = datetime.combine(date(1900, 1, 1), value)
    elif isinstance(value, datetime):
        moment = value
    else:
        moment = datetime.combine(value, time())
    marked, twelve_hour = _ampm(tokens)
    runs = _date_runs(marked)
    parts: list[str] = []
    for index, (code, text) in enumerate(runs):
        if not code:
            parts.append(text)
        elif text == "AM/PM":
            parts.append("AM" if moment.hour < 12 else "PM")
        elif text.casefold() == "a/p":
            letter = "A" if moment.hour < 12 else "P"
            parts.append(letter if text[0] == "A" else letter.lower())
        elif text.casefold()[0] in _DATE_CODES:
            minute = text.casefold()[0] == "m" and _is_minute(runs, index)
            parts.append(_date_part(moment, text, minute, twelve_hour))
        elif text == "0" and parts and parts[-1] == ".":
            parts.append("0")  # fractional seconds; stored values are whole seconds
        else:
            parts.append(text)
    return "".join(parts).strip()


def display_text(value: object, number_format: str = GENERAL) -> str:
    """What the cell shows: ``""`` for no value, ``TRUE``/``FALSE`` for booleans."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, date | time):
        return format_date(value, number_format)
    if isinstance(value, int | float):
        return format_number(value, number_format)
    return str(value)
