"""read_value: printed attribute text read as its catalog kind. Values are synthetic."""

from __future__ import annotations

from decimal import Decimal

import pytest

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import PackageType
from releasegate_core.notation import PhaseWire, SystemConfiguration, VoltageSystem
from releasegate_core.units import BaseUnit, Quantity
from releasegate_rules.values import read_value, relative_difference

SWGR = load_catalog(PackageType.SWITCHGEAR)
XFMR = load_catalog(PackageType.TRANSFORMER)
GEN = load_catalog(PackageType.GENERATOR)


def amps(value: str) -> Quantity:
    return Quantity(value=Decimal(value), unit=BaseUnit.AMPERE)


@pytest.mark.parametrize("text", ["4000 A", "4,000A", "4000 amps", "4 kA"])
def test_current_reads_every_notation_as_the_same_value(text: str) -> None:
    reading = read_value(SWGR.get("main_bus_ampacity"), text)
    assert reading.problem is None
    assert reading.value == amps("4000")


def test_current_with_two_values_is_a_problem() -> None:
    reading = read_value(SWGR.get("main_bus_ampacity"), "3200 A or 4000 A")
    assert reading.value is None
    assert reading.problem is not None
    assert "more than one" in reading.problem


@pytest.mark.parametrize(
    ("key", "text", "expected"),
    [
        ("main_breaker_frame", "3200AF/3200AT", "3200"),
        ("main_breaker_trip", "3200AF/2500AT", "2500"),
        ("main_breaker_frame", "4000AF", "4000"),
        ("main_breaker_trip", "4000 AT", "4000"),
        ("main_breaker_frame", "Main breaker 4000AF/4000AT", "4000"),
    ],
)
def test_breaker_ratings_pick_frame_or_trip(key: str, text: str, expected: str) -> None:
    reading = read_value(SWGR.get(key), text)
    assert reading.problem is None
    assert reading.value == amps(expected)


@pytest.mark.parametrize("text", ["65 kAIC", "65,000 A interrupting", "65kA AIC"])
def test_interrupting_rating(text: str) -> None:
    reading = read_value(SWGR.get("interrupting_rating"), text)
    assert reading.problem is None
    assert reading.value == amps("65000")
    assert reading.display == "65 kA"


def test_an_sccr_is_not_read_as_an_interrupting_rating() -> None:
    reading = read_value(SWGR.get("interrupting_rating"), "65 kA SCCR")
    assert reading.value is None
    assert reading.problem is not None
    assert "not interrupting" in reading.problem


def test_withstand_rating() -> None:
    reading = read_value(SWGR.get("bus_bracing"), "65 kA short-time withstand")
    assert reading.value == amps("65000")


def test_wye_voltage_system() -> None:
    reading = read_value(SWGR.get("system_voltage"), "480Y/277V")
    assert isinstance(reading.value, VoltageSystem)
    assert reading.value.line_to_line.value == 480
    assert reading.value.line_to_neutral is not None
    assert reading.value.line_to_neutral.value == 277
    assert reading.display.startswith("480 V/277 V")


def test_phase_and_wire() -> None:
    reading = read_value(SWGR.get("phase_wire"), "3-phase, 4-wire")
    assert reading.value == PhaseWire(phases=3, wires=4)


def test_listing_standards_are_a_set() -> None:
    reading = read_value(SWGR.get("ul_standard"), "UL 1558 and UL 489")
    assert reading.value == frozenset({"UL 1558", "UL 489"})


def test_non_ul_standards_are_read_too() -> None:
    reading = read_value(GEN.get("ul_standard"), "ISO 8528-5")
    assert reading.value == frozenset({"ISO 8528-5"})


def test_text_without_a_standard_is_a_problem() -> None:
    assert read_value(SWGR.get("ul_standard"), "listed").problem is not None


def test_enum_maps_wordings_to_the_canonical_value() -> None:
    reading = read_value(SWGR.get("breaker_type"), "Drawout")
    assert reading.problem is None
    assert reading.value == SWGR.get("breaker_type").canonical_enum("Drawout")


def test_unknown_enum_wording_is_a_problem() -> None:
    assert read_value(SWGR.get("breaker_type"), "bolted to the floor").problem is not None


def test_integer() -> None:
    assert read_value(SWGR.get("number_of_sections"), "6").value == 6
    assert read_value(SWGR.get("number_of_sections"), "6 or 7").problem is not None


def test_nema_enclosure() -> None:
    reading = read_value(SWGR.get("enclosure"), "NEMA 1 indoor")
    assert reading.display == "NEMA 1"


def test_conductor_material() -> None:
    assert read_value(SWGR.get("bus_material"), "Silver-plated copper").value == "copper"


def test_naming_both_materials_is_a_problem() -> None:
    reading = read_value(SWGR.get("bus_material"), "copper or aluminum")
    assert reading.value is None
    assert reading.problem is not None


def test_transformer_impedance_and_winding() -> None:
    impedance = read_value(XFMR.get("impedance"), "5.75 %Z")
    assert impedance.value == Quantity(value=Decimal("5.75"), unit=BaseUnit.PERCENT)
    winding = read_value(XFMR.get("winding_configuration"), "Delta-Wye")
    assert winding.problem is None
    assert winding.display == f"{SystemConfiguration.DELTA.value}-{SystemConfiguration.WYE.value}"


def test_free_text_is_normalized() -> None:
    reading = read_value(GEN.get("enclosure"), "Level 2  Sound-Attenuated enclosure")
    assert reading.value == "level 2 sound attenuated enclosure"
    assert reading.display == "Level 2 Sound-Attenuated enclosure"


def test_blank_text_is_a_problem() -> None:
    assert read_value(SWGR.get("main_bus_ampacity"), "  ").problem == "blank value"


def test_relative_difference() -> None:
    assert relative_difference(Decimal("5.9"), Decimal("5.75")) == pytest.approx(
        Decimal("2.6087"), abs=Decimal("0.001")
    )
    assert relative_difference(Decimal(0), Decimal(0)) == 0
    assert relative_difference(Decimal(1), Decimal(0)) == Decimal("Infinity")
