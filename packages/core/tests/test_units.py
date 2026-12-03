from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from releasegate_core.units import (
    BaseUnit,
    Quantity,
    QuantityRange,
    UnitError,
    format_quantity,
    parse_quantity,
    parse_range,
)

D = Decimal

QUANTITY_CASES: list[tuple[str, Decimal, BaseUnit]] = [
    ("4000 A", D(4000), BaseUnit.AMPERE),
    ("4000A", D(4000), BaseUnit.AMPERE),
    ("4,000 A", D(4000), BaseUnit.AMPERE),
    ("4000 amps", D(4000), BaseUnit.AMPERE),
    ("4000 Amp", D(4000), BaseUnit.AMPERE),
    ("3200 amperes", D(3200), BaseUnit.AMPERE),
    ("65 kA", D(65000), BaseUnit.AMPERE),
    ("65kA", D(65000), BaseUnit.AMPERE),
    ("65 KA", D(65000), BaseUnit.AMPERE),
    ("42.5 kA", D(42500), BaseUnit.AMPERE),
    ("480 V", D(480), BaseUnit.VOLT),
    ("480V", D(480), BaseUnit.VOLT),
    ("480 volts", D(480), BaseUnit.VOLT),
    ("13.8 kV", D(13800), BaseUnit.VOLT),
    ("13.8kV", D(13800), BaseUnit.VOLT),
    ("15 KV", D(15000), BaseUnit.VOLT),
    ("2500 kVA", D(2500000), BaseUnit.VOLT_AMPERE),
    ("2,500 KVA", D(2500000), BaseUnit.VOLT_AMPERE),
    ("2.5 MVA", D(2500000), BaseUnit.VOLT_AMPERE),
    ("750 VA", D(750), BaseUnit.VOLT_AMPERE),
    ("1500 kW", D(1500000), BaseUnit.WATT),
    ("2 MW", D(2000000), BaseUnit.WATT),
    ("500 W", D(500), BaseUnit.WATT),
    ("5.75%", D("5.75"), BaseUnit.PERCENT),
    ("5.75 %", D("5.75"), BaseUnit.PERCENT),
    ("6 percent", D(6), BaseUnit.PERCENT),
    ("60 Hz", D(60), BaseUnit.HERTZ),
    ("50Hz", D(50), BaseUnit.HERTZ),
    ("38 weeks", D(38), BaseUnit.WEEK),
    ("38 wks", D(38), BaseUnit.WEEK),
    ("1 week", D(1), BaseUnit.WEEK),
    ("12 wk", D(12), BaseUnit.WEEK),
    ("14 days", D(14), BaseUnit.DAY),
    ("1 day", D(1), BaseUnit.DAY),
    ("  480   V  ", D(480), BaseUnit.VOLT),
    ("0.5 kA", D(500), BaseUnit.AMPERE),
]


@pytest.mark.parametrize(("text", "value", "unit"), QUANTITY_CASES)
def test_parse_quantity(text: str, value: Decimal, unit: BaseUnit) -> None:
    quantity = parse_quantity(text)
    assert quantity.unit is unit
    assert quantity.value == value


@pytest.mark.parametrize(
    "text",
    [
        "",
        "4000",
        "4000 furlongs",
        "A",
        "kA",
        "four thousand A",
        "4000 AF",
        "65 kAIC",
        "1,2,3 A",
        "-5 A",
    ],
)
def test_parse_quantity_rejects_unknown_or_incomplete(text: str) -> None:
    with pytest.raises(UnitError):
        parse_quantity(text)


def test_weeks_and_days_are_not_interconvertible() -> None:
    assert parse_quantity("2 weeks") != parse_quantity("14 days")


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("65 kA", "65000 A"),
        ("13.8 kV", "13800 V"),
        ("2.5 MVA", "2500 kVA"),
        ("2 MW", "2000 kW"),
        ("0.48 kV", "480 V"),
    ],
)
def test_equivalent_units_compare_equal(left: str, right: str) -> None:
    assert parse_quantity(left) == parse_quantity(right)


def test_quantity_orders_within_a_unit() -> None:
    assert parse_quantity("3200 A") < parse_quantity("4000 A")
    assert parse_quantity("65 kA") >= parse_quantity("42 kA")


def test_quantity_comparison_across_dimensions_raises() -> None:
    with pytest.raises(UnitError, match="different units"):
        _ = parse_quantity("480 V") < parse_quantity("4000 A")


@pytest.mark.parametrize(
    ("text", "low", "high", "unit"),
    [
        ("38-44 weeks", D(38), D(44), BaseUnit.WEEK),
        ("38 - 44 weeks", D(38), D(44), BaseUnit.WEEK),
        ("38\u201344 wks", D(38), D(44), BaseUnit.WEEK),
        ("38 to 44 weeks", D(38), D(44), BaseUnit.WEEK),
        ("30 weeks", D(30), D(30), BaseUnit.WEEK),
        ("10-14 days", D(10), D(14), BaseUnit.DAY),
        ("5.5-5.75%", D("5.5"), D("5.75"), BaseUnit.PERCENT),
    ],
)
def test_parse_range(text: str, low: Decimal, high: Decimal, unit: BaseUnit) -> None:
    parsed = parse_range(text)
    assert parsed.low == Quantity(value=low, unit=unit)
    assert parsed.high == Quantity(value=high, unit=unit)


@pytest.mark.parametrize("text", ["44-38 weeks", "38-44", "38 weeks - 44 days", "weeks"])
def test_parse_range_rejects_bad_ranges(text: str) -> None:
    with pytest.raises(UnitError):
        parse_range(text)


def test_range_requires_matching_units() -> None:
    with pytest.raises(ValueError, match="same unit"):
        QuantityRange(
            low=Quantity(value=D(1), unit=BaseUnit.WEEK),
            high=Quantity(value=D(2), unit=BaseUnit.DAY),
        )


@pytest.mark.parametrize(
    ("text", "formatted"),
    [
        ("65000 A", "65 kA"),
        ("4000 A", "4000 A"),
        ("13800 V", "13.8 kV"),
        ("480 V", "480 V"),
        ("2500 kVA", "2500 kVA"),
        ("2.5 MVA", "2500 kVA"),
        ("1500 kW", "1500 kW"),
        ("5.75%", "5.75 %"),
        ("38 weeks", "38 wk"),
    ],
)
def test_format_quantity(text: str, formatted: str) -> None:
    assert format_quantity(parse_quantity(text)) == formatted


_units = st.sampled_from(["A", "kA", "V", "kV", "VA", "kVA", "MVA", "W", "kW", "MW", "%", "Hz"])
_values = st.decimals(min_value=D("0.01"), max_value=D(100000), places=2, allow_nan=False)


@given(_values, _units)
def test_property_format_parse_round_trip(value: Decimal, unit: str) -> None:
    quantity = parse_quantity(f"{value} {unit}")
    assert parse_quantity(format_quantity(quantity)) == quantity


@given(st.integers(min_value=1, max_value=500))
def test_property_kilo_prefix_equivalence(value: int) -> None:
    assert parse_quantity(f"{value} kA") == parse_quantity(f"{value * 1000} A")
    assert parse_quantity(f"{value} kV") == parse_quantity(f"{value * 1000} V")
    assert parse_quantity(f"{value} MVA") == parse_quantity(f"{value * 1000} kVA")


@given(st.integers(min_value=0, max_value=200), st.integers(min_value=0, max_value=200))
def test_property_range_bounds_are_ordered(a: int, b: int) -> None:
    low, high = sorted((a, b))
    parsed = parse_range(f"{low}-{high} weeks")
    assert parsed.low <= parsed.high
