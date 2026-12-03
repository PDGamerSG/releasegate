from decimal import Decimal

import pytest

from releasegate_core.notation import (
    AmbiguousNotationError,
    BreakerRating,
    ConductorMaterial,
    PhaseWire,
    ShortCircuitKind,
    SystemConfiguration,
    find_breaker_rating,
    find_conductor_material,
    find_impedance,
    find_nema_enclosure,
    find_phase_wire,
    find_short_circuit_ratings,
    find_ul_standards,
    find_voltage_system,
    find_winding_configuration,
)
from releasegate_core.units import BaseUnit, Quantity


def amps(value: int) -> Quantity:
    return Quantity(value=Decimal(value), unit=BaseUnit.AMPERE)


def volts(value: int) -> Quantity:
    return Quantity(value=Decimal(value), unit=BaseUnit.VOLT)


@pytest.mark.parametrize(
    ("text", "frame", "trip"),
    [
        ("4000AF/4000AT", 4000, 4000),
        ("Main breaker 4000AF/4000AT", 4000, 4000),
        ("MAIN: 3200AF/3200AT", 3200, 3200),
        ("4000 AF / 3200 AT", 4000, 3200),
        ("1200AF, 800AT", 1200, 800),
        ("800AT/1200AF", 1200, 800),
        ("4000A frame / 3200A trip", 4000, 3200),
        ("2000 A frame with 1600 A trip", 2000, 1600),
        ("Feeder 1,200AF/1,000AT", 1200, 1000),
    ],
)
def test_breaker_frame_and_trip(text: str, frame: int, trip: int) -> None:
    assert find_breaker_rating(text) == BreakerRating(frame=amps(frame), trip=amps(trip))


def test_breaker_frame_only() -> None:
    assert find_breaker_rating("Main 4000AF electrically operated") == BreakerRating(
        frame=amps(4000)
    )


@pytest.mark.parametrize("text", ["4000 A main bus", "Main breaker, see schedule", ""])
def test_breaker_absent(text: str) -> None:
    assert find_breaker_rating(text) is None


def test_breaker_conflict_raises() -> None:
    with pytest.raises(AmbiguousNotationError):
        find_breaker_rating("4000AF/4000AT or 3200AF/3200AT")


def test_breaker_trip_above_frame_raises() -> None:
    with pytest.raises(AmbiguousNotationError, match="trip exceeds frame"):
        find_breaker_rating("800AF/1200AT")


@pytest.mark.parametrize(
    ("text", "kind", "value"),
    [
        ("65 kAIC", ShortCircuitKind.INTERRUPTING, 65000),
        ("65kAIC", ShortCircuitKind.INTERRUPTING, 65000),
        ("65 kA IC", ShortCircuitKind.INTERRUPTING, 65000),
        ("65kA AIC", ShortCircuitKind.INTERRUPTING, 65000),
        ("100 kA (AIC)", ShortCircuitKind.INTERRUPTING, 100000),
        ("65,000 AIC", ShortCircuitKind.INTERRUPTING, 65000),
        ("Interrupting rating: 85 kA", ShortCircuitKind.INTERRUPTING, 85000),
        ("AIC rating 42kA", ShortCircuitKind.INTERRUPTING, 42000),
        ("SCCR 65 kA", ShortCircuitKind.SCCR, 65000),
        ("65 kA SCCR", ShortCircuitKind.SCCR, 65000),
        ("100kA SCCR at 480V", ShortCircuitKind.SCCR, 100000),
        ("Short-circuit current rating (SCCR): 100 kA", ShortCircuitKind.SCCR, 100000),
        ("Short circuit current rating 65kA", ShortCircuitKind.SCCR, 65000),
        ("65 kA bus bracing", ShortCircuitKind.WITHSTAND, 65000),
        ("Bus braced for 100 kA", ShortCircuitKind.WITHSTAND, 100000),
        ("Short-time withstand: 65 kA", ShortCircuitKind.WITHSTAND, 65000),
    ],
)
def test_short_circuit_kinds(text: str, kind: ShortCircuitKind, value: int) -> None:
    assert find_short_circuit_ratings(text) == {kind: amps(value)}


def test_kaic_and_sccr_are_different_fields() -> None:
    ratings = find_short_circuit_ratings("Breakers 65 kAIC; assembly SCCR 100 kA")
    assert ratings == {
        ShortCircuitKind.INTERRUPTING: amps(65000),
        ShortCircuitKind.SCCR: amps(100000),
    }


@pytest.mark.parametrize("text", ["65 kA", "rated 65kA", "4000 A"])
def test_bare_current_is_not_a_short_circuit_rating(text: str) -> None:
    assert find_short_circuit_ratings(text) == {}


def test_conflicting_interrupting_ratings_raise() -> None:
    with pytest.raises(AmbiguousNotationError):
        find_short_circuit_ratings("65 kAIC main, 100 kAIC feeders")


@pytest.mark.parametrize(
    ("text", "ll", "ln", "config"),
    [
        ("480Y/277V", 480, 277, SystemConfiguration.WYE),
        ("480Y/277 VAC", 480, 277, SystemConfiguration.WYE),
        ("208Y/120V", 208, 120, SystemConfiguration.WYE),
        ("480/277V", 480, 277, SystemConfiguration.WYE),
        ("12470Y/7200V", 12470, 7200, SystemConfiguration.WYE),
        ("13.8kV/7.97kV", 13800, 7970, SystemConfiguration.WYE),
        ("240/120V", 240, 120, None),
    ],
)
def test_voltage_pairs(text: str, ll: int, ln: int, config: SystemConfiguration | None) -> None:
    system = find_voltage_system(text)
    assert system is not None
    assert system.line_to_line == volts(ll)
    assert system.line_to_neutral == volts(ln)
    assert system.configuration is config


@pytest.mark.parametrize(
    ("text", "ll", "config"),
    [
        ("480V", 480, None),
        ("480 VAC, 3 phase", 480, None),
        ("13.8 kV", 13800, None),
        ("4160V", 4160, None),
        ("480V delta", 480, SystemConfiguration.DELTA),
        ("480 V 3-wire Δ", 480, SystemConfiguration.DELTA),
        ("15 kV wye", 15000, SystemConfiguration.WYE),
    ],
)
def test_single_voltages(text: str, ll: int, config: SystemConfiguration | None) -> None:
    system = find_voltage_system(text)
    assert system is not None
    assert system.line_to_line == volts(ll)
    assert system.line_to_neutral is None
    assert system.configuration is config


def test_voltage_conflict_raises() -> None:
    with pytest.raises(AmbiguousNotationError):
        find_voltage_system("480Y/277V or 208Y/120V")


@pytest.mark.parametrize(
    ("text", "phases", "wires"),
    [
        ("3PH 4W", 3, 4),
        ("3PH, 3W", 3, 3),
        ("3Ø 4W", 3, 4),
        ("3 phase 4 wire", 3, 4),
        ("3-phase, 4-wire", 3, 4),
        ("3P4W", 3, 4),
        ("1PH 3W", 1, 3),
        ("480Y/277V 3PH 4W 60Hz", 3, 4),
    ],
)
def test_phase_wire(text: str, phases: int, wires: int) -> None:
    assert find_phase_wire(text) == PhaseWire(phases=phases, wires=wires)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("NEMA 3R", "3R"),
        ("NEMA Type 3R", "3R"),
        ("NEMA 1", "1"),
        ("NEMA-12", "12"),
        ("nema 4x stainless", "4X"),
        ("Outdoor NEMA 3R walk-in", "3R"),
        ("Type 1 enclosure", "1"),
    ],
)
def test_nema_enclosure(text: str, expected: str) -> None:
    assert find_nema_enclosure(text) == expected


def test_unknown_nema_type_raises() -> None:
    with pytest.raises(AmbiguousNotationError, match="unknown NEMA type"):
        find_nema_enclosure("NEMA 9Q")


def test_conflicting_nema_types_raise() -> None:
    with pytest.raises(AmbiguousNotationError):
        find_nema_enclosure("NEMA 1 indoor; NEMA 3R outdoor")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("UL 891", {"UL 891"}),
        ("UL891 listed", {"UL 891"}),
        ("UL-1558 switchgear", {"UL 1558"}),
        ("UL 1066 / UL 1558", {"UL 1066", "UL 1558"}),
        ("Listed to UL 1008", {"UL 1008"}),
        ("no listing stated", set[str]()),
    ],
)
def test_ul_standards(text: str, expected: set[str]) -> None:
    assert find_ul_standards(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3000A copper bus", ConductorMaterial.COPPER),
        ("Tin-plated copper", ConductorMaterial.COPPER),
        ("Cu bus", ConductorMaterial.COPPER),
        ("aluminum bus", ConductorMaterial.ALUMINUM),
        ("Aluminium windings", ConductorMaterial.ALUMINUM),
        ("Al", ConductorMaterial.ALUMINUM),
        ("bus material per spec", None),
    ],
)
def test_conductor_material(text: str, expected: ConductorMaterial | None) -> None:
    assert find_conductor_material(text) is expected


def test_conductor_material_conflict_raises() -> None:
    with pytest.raises(AmbiguousNotationError):
        find_conductor_material("copper or aluminum bus")


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("5.75% Z", "5.75"),
        ("5.75 %Z", "5.75"),
        ("Z = 5.75%", "5.75"),
        ("%Z 6.5", "6.5"),
        ("Impedance: 5.75%", "5.75"),
        ("5.75% impedance", "5.75"),
    ],
)
def test_impedance(text: str, value: str) -> None:
    assert find_impedance(text) == Quantity(value=Decimal(value), unit=BaseUnit.PERCENT)


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("Delta-Wye", "delta-wye"),
        ("delta / wye grounded", "delta-wye"),
        ("Δ-Y", "delta-wye"),
        ("Dyn1", "delta-wye"),
        ("Dyn11", "delta-wye"),
        ("Wye-Wye", "wye-wye"),
        ("YNyn0", "wye-wye"),
        ("Delta-Delta", "delta-delta"),
    ],
)
def test_winding_configuration(text: str, label: str) -> None:
    winding = find_winding_configuration(text)
    assert winding is not None
    assert winding.label() == label


def test_voltage_pair_is_not_a_winding() -> None:
    assert find_winding_configuration("480Y/277V") is None
