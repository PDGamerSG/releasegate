"""Property tests: notation rendered in any supported style parses back to its values."""

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from releasegate_core.notation import (
    NEMA_TYPES,
    BreakerRating,
    ShortCircuitKind,
    find_breaker_rating,
    find_nema_enclosure,
    find_phase_wire,
    find_short_circuit_ratings,
    find_voltage_system,
)
from releasegate_core.units import BaseUnit, Quantity

FRAMES = st.sampled_from([100, 225, 400, 600, 800, 1200, 1600, 2000, 2500, 3000, 3200, 4000, 5000])
SEPARATORS = st.sampled_from(["/", " / ", ", ", " "])
KA = st.integers(min_value=10, max_value=200)


def amps(value: int) -> Quantity:
    return Quantity(value=Decimal(value), unit=BaseUnit.AMPERE)


@given(FRAMES, st.data(), SEPARATORS, st.booleans(), st.booleans())
def test_breaker_round_trip(
    frame: int, data: st.DataObject, sep: str, spaced: bool, trip_first: bool
) -> None:
    trip = data.draw(st.integers(min_value=1, max_value=frame))
    gap = " " if spaced else ""
    af, at = f"{frame}{gap}AF", f"{trip}{gap}AT"
    text = f"{at}{sep}{af}" if trip_first else f"{af}{sep}{at}"
    assert find_breaker_rating(text) == BreakerRating(frame=amps(frame), trip=amps(trip))


@given(KA, st.sampled_from(["{v} kAIC", "{v}kAIC", "{v} kA IC", "{v}kA AIC", "AIC rating {v} kA"]))
def test_interrupting_round_trip(value: int, template: str) -> None:
    ratings = find_short_circuit_ratings(template.format(v=value))
    assert ratings == {ShortCircuitKind.INTERRUPTING: amps(value * 1000)}


@given(KA, st.sampled_from(["SCCR {v} kA", "{v} kA SCCR", "{v}kA SCCR", "SCCR: {v}kA"]))
def test_sccr_round_trip(value: int, template: str) -> None:
    ratings = find_short_circuit_ratings(template.format(v=value))
    assert ratings == {ShortCircuitKind.SCCR: amps(value * 1000)}


@given(KA, KA)
def test_kaic_and_sccr_never_merge(kaic: int, sccr: int) -> None:
    ratings = find_short_circuit_ratings(f"Devices {kaic} kAIC. Assembly SCCR {sccr} kA.")
    assert ratings[ShortCircuitKind.INTERRUPTING] == amps(kaic * 1000)
    assert ratings[ShortCircuitKind.SCCR] == amps(sccr * 1000)


@given(st.sampled_from([(208, 120), (480, 277), (600, 347), (12470, 7200), (13200, 7620)]))
def test_wye_voltage_round_trip(pair: tuple[int, int]) -> None:
    ll, ln = pair
    system = find_voltage_system(f"{ll}Y/{ln}V")
    assert system is not None
    assert system.line_to_line.value == ll
    assert system.line_to_neutral is not None
    assert system.line_to_neutral.value == ln


@given(
    st.sampled_from([1, 3]),
    st.integers(min_value=2, max_value=4),
    st.sampled_from(["PH", "phase", "Ø"]),
)
def test_phase_wire_round_trip(phases: int, wires: int, word: str) -> None:
    parsed = find_phase_wire(f"{phases}{word} {wires}W")
    assert parsed is not None
    assert (parsed.phases, parsed.wires) == (phases, wires)


@given(
    st.sampled_from(sorted(NEMA_TYPES)), st.sampled_from(["NEMA {t}", "NEMA Type {t}", "NEMA-{t}"])
)
def test_nema_round_trip(nema_type: str, template: str) -> None:
    assert find_nema_enclosure(template.format(t=nema_type)) == nema_type
