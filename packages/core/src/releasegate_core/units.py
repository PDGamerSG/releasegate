"""Quantities with units, parsed exactly and normalized before any comparison.

Values are ``Decimal`` in a base unit (amperes, volts, volt-amperes, watts, percent,
hertz, weeks or days), so "65 kA" equals "65000 A" exactly. Unknown or missing units raise
:class:`UnitError`; nothing is guessed.

Weeks and days are separate units on purpose. Whether a week is five working days or
seven calendar days depends on the quote and the calendar, which the schedule engine
decides (SPEC §7.1).
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator


class UnitError(ValueError):
    """Raised when text is not a quantity with a known unit."""


class BaseUnit(StrEnum):
    AMPERE = "A"
    VOLT = "V"
    VOLT_AMPERE = "VA"
    WATT = "W"
    PERCENT = "%"
    HERTZ = "Hz"
    WEEK = "wk"
    DAY = "d"


_THOUSAND = Decimal(1000)
_MILLION = Decimal(1_000_000)

_UNIT_ALIASES: dict[str, tuple[BaseUnit, Decimal]] = {
    "a": (BaseUnit.AMPERE, Decimal(1)),
    "amp": (BaseUnit.AMPERE, Decimal(1)),
    "amps": (BaseUnit.AMPERE, Decimal(1)),
    "ampere": (BaseUnit.AMPERE, Decimal(1)),
    "amperes": (BaseUnit.AMPERE, Decimal(1)),
    "ka": (BaseUnit.AMPERE, _THOUSAND),
    "kiloamp": (BaseUnit.AMPERE, _THOUSAND),
    "kiloamps": (BaseUnit.AMPERE, _THOUSAND),
    "v": (BaseUnit.VOLT, Decimal(1)),
    "volt": (BaseUnit.VOLT, Decimal(1)),
    "volts": (BaseUnit.VOLT, Decimal(1)),
    "kv": (BaseUnit.VOLT, _THOUSAND),
    "va": (BaseUnit.VOLT_AMPERE, Decimal(1)),
    "kva": (BaseUnit.VOLT_AMPERE, _THOUSAND),
    "mva": (BaseUnit.VOLT_AMPERE, _MILLION),
    "w": (BaseUnit.WATT, Decimal(1)),
    "kw": (BaseUnit.WATT, _THOUSAND),
    "mw": (BaseUnit.WATT, _MILLION),
    "%": (BaseUnit.PERCENT, Decimal(1)),
    "percent": (BaseUnit.PERCENT, Decimal(1)),
    "pct": (BaseUnit.PERCENT, Decimal(1)),
    "hz": (BaseUnit.HERTZ, Decimal(1)),
    "wk": (BaseUnit.WEEK, Decimal(1)),
    "wks": (BaseUnit.WEEK, Decimal(1)),
    "week": (BaseUnit.WEEK, Decimal(1)),
    "weeks": (BaseUnit.WEEK, Decimal(1)),
    "d": (BaseUnit.DAY, Decimal(1)),
    "day": (BaseUnit.DAY, Decimal(1)),
    "days": (BaseUnit.DAY, Decimal(1)),
}

NUMBER_PATTERN = r"(?:\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?|\.\d+)"
_QUANTITY_RE = re.compile(rf"^\s*(?P<num>{NUMBER_PATTERN})\s*(?P<unit>[A-Za-z%]+)\s*$")
_RANGE_RE = re.compile(
    rf"^\s*(?P<low>{NUMBER_PATTERN})\s*(?:-|\u2013|\u2014|to)\s*(?P<high>{NUMBER_PATTERN})"
    rf"\s*(?P<unit>[A-Za-z%]+)\s*$",
    re.IGNORECASE,
)


def parse_number(text: str) -> Decimal:
    """Parse a plain decimal number, allowing thousands separators."""
    cleaned = text.strip().replace(",", "")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise UnitError(f"{text!r} is not a number") from exc
    if not value.is_finite():
        raise UnitError(f"{text!r} is not a finite number")
    return value


def _tidy(value: Decimal) -> Decimal:
    """Drop trailing zeros without switching to exponent notation."""
    if value == value.to_integral_value():
        return value.quantize(Decimal(1))
    return value.normalize()


def _unit_for(symbol: str) -> tuple[BaseUnit, Decimal]:
    try:
        return _UNIT_ALIASES[symbol.lower()]
    except KeyError as exc:
        raise UnitError(f"unknown unit {symbol!r}") from exc


class Quantity(BaseModel):
    """An exact value in a base unit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: Decimal
    unit: BaseUnit

    @model_validator(mode="after")
    def _non_negative(self) -> Self:
        if self.value < 0:
            raise ValueError("quantities in ReleaseGate are never negative")
        object.__setattr__(self, "value", _tidy(self.value))
        return self

    def _check_same_unit(self, other: Quantity) -> None:
        if self.unit is not other.unit:
            raise UnitError(f"cannot compare different units {self.unit} and {other.unit}")

    def __lt__(self, other: Quantity) -> bool:
        self._check_same_unit(other)
        return self.value < other.value

    def __le__(self, other: Quantity) -> bool:
        self._check_same_unit(other)
        return self.value <= other.value

    def __gt__(self, other: Quantity) -> bool:
        self._check_same_unit(other)
        return self.value > other.value

    def __ge__(self, other: Quantity) -> bool:
        self._check_same_unit(other)
        return self.value >= other.value


class QuantityRange(BaseModel):
    """An inclusive range such as a lead time of 38-44 weeks."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    low: Quantity
    high: Quantity

    @model_validator(mode="after")
    def _ordered_same_unit(self) -> Self:
        if self.low.unit is not self.high.unit:
            raise ValueError("range bounds must use the same unit")
        if self.low.value > self.high.value:
            raise ValueError("range low bound exceeds high bound")
        return self


def quantity(value: Decimal | int | str, unit: BaseUnit) -> Quantity:
    """Build a quantity from a number already in base units."""
    number = value if isinstance(value, Decimal) else parse_number(str(value))
    return Quantity(value=number, unit=unit)


def parse_quantity(text: str) -> Quantity:
    """Parse text such as ``"65 kA"`` or ``"2,500 kVA"`` into base units."""
    match = _QUANTITY_RE.match(text)
    if match is None:
        raise UnitError(f"{text!r} is not a number followed by a unit")
    base, factor = _unit_for(match["unit"])
    return Quantity(value=parse_number(match["num"]) * factor, unit=base)


def parse_range(text: str) -> QuantityRange:
    """Parse ``"38-44 weeks"`` or ``"38 to 44 weeks"``; a single value gives low == high."""
    match = _RANGE_RE.match(text)
    if match is None:
        single = parse_quantity(text)
        return QuantityRange(low=single, high=single)
    base, factor = _unit_for(match["unit"])
    low = Quantity(value=parse_number(match["low"]) * factor, unit=base)
    high = Quantity(value=parse_number(match["high"]) * factor, unit=base)
    if low.value > high.value:
        raise UnitError(f"range {text!r} runs backwards")
    return QuantityRange(low=low, high=high)


def _format_number(value: Decimal) -> str:
    return format(_tidy(value), "f")


def format_quantity(q: Quantity) -> str:
    """Human-readable form that :func:`parse_quantity` reads back to the same value."""
    value = q.value
    match q.unit:
        case BaseUnit.AMPERE if value >= 10 * _THOUSAND:
            return f"{_format_number(value / _THOUSAND)} kA"
        case BaseUnit.VOLT if value >= _THOUSAND:
            return f"{_format_number(value / _THOUSAND)} kV"
        case BaseUnit.VOLT_AMPERE if value >= _THOUSAND:
            return f"{_format_number(value / _THOUSAND)} kVA"
        case BaseUnit.WATT if value >= _THOUSAND:
            return f"{_format_number(value / _THOUSAND)} kW"
        case _:
            return f"{_format_number(value)} {q.unit.value}"
