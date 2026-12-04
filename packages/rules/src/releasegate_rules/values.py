"""Read an attribute's printed text into a value the code can compare (SPEC §4.3).

Each catalog ``kind`` has one reader. Readers use the notation parsers in
:mod:`releasegate_core.notation` and the unit parser in :mod:`releasegate_core.units`, so
``65,000 A`` and ``65 kA`` compare equal, ``480Y/277V`` is a wye system, and
``3200AF/3200AT`` carries both a frame and a trip.

A reader returns a :class:`Reading`. When the text cannot be read as its kind, or states
two values (``65 kAIC, 42 kAIC``), the reading carries a ``problem`` instead of a value,
and the comparison becomes unresolved. Free text is compared after normalizing case,
spacing and punctuation; when two texts still differ, the code does not judge whether
they mean the same thing, and a person must.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from releasegate_core.catalog import AttributeSpec, ValueKind, normalize_label
from releasegate_core.notation import (
    AmbiguousNotationError,
    PhaseWire,
    ShortCircuitKind,
    VoltageSystem,
    WindingConfiguration,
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
from releasegate_core.units import (
    NUMBER_PATTERN,
    BaseUnit,
    Quantity,
    UnitError,
    format_quantity,
    parse_number,
    parse_quantity,
)

type Value = (
    Quantity | VoltageSystem | PhaseWire | WindingConfiguration | frozenset[str] | str | int
)

_EXPECTED_UNIT = {
    ValueKind.CURRENT: BaseUnit.AMPERE,
    ValueKind.VOLTAGE: BaseUnit.VOLT,
    ValueKind.APPARENT_POWER: BaseUnit.VOLT_AMPERE,
    ValueKind.REAL_POWER: BaseUnit.WATT,
    ValueKind.PERCENT: BaseUnit.PERCENT,
    ValueKind.FREQUENCY: BaseUnit.HERTZ,
    ValueKind.BREAKER_FRAME: BaseUnit.AMPERE,
    ValueKind.BREAKER_TRIP: BaseUnit.AMPERE,
    ValueKind.INTERRUPTING: BaseUnit.AMPERE,
    ValueKind.SCCR: BaseUnit.AMPERE,
    ValueKind.WITHSTAND: BaseUnit.AMPERE,
}
_SHORT_CIRCUIT = {
    ValueKind.INTERRUPTING: ShortCircuitKind.INTERRUPTING,
    ValueKind.SCCR: ShortCircuitKind.SCCR,
    ValueKind.WITHSTAND: ShortCircuitKind.WITHSTAND,
}
_QUANTITY_IN_TEXT = re.compile(rf"(?P<num>{NUMBER_PATTERN})\s*(?P<unit>[A-Za-z%]+)")
_INTEGER = re.compile(r"\b\d{1,4}\b")
_OTHER_STANDARD = re.compile(
    r"\b(?P<body>ISO|IEC|IEEE|NFPA|ANSI|CSA)\s*[-\s]?\s*(?P<n>[A-Z]?\d+(?:[.\-/]\d+)*)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Reading:
    value: Value | None = None
    display: str = ""
    """The value in a canonical written form, for findings."""
    problem: str | None = None


def _bad(problem: str) -> Reading:
    return Reading(problem=problem)


def _quantities(text: str, unit: BaseUnit) -> list[Quantity]:
    found: list[Quantity] = []
    try:
        found.append(parse_quantity(text))
    except (UnitError, ValueError, ArithmeticError):
        for match in _QUANTITY_IN_TEXT.finditer(text):
            try:
                found.append(parse_quantity(f"{match['num']} {match['unit']}"))
            except (UnitError, ValueError, ArithmeticError):
                continue
    return [q for q in dict.fromkeys(found) if q.unit is unit]


def _one_quantity(text: str, unit: BaseUnit) -> Reading:
    found = _quantities(text, unit)
    if not found:
        return _bad(f"no {unit.value} value in {text!r}")
    if len(found) > 1:
        return _bad(f"more than one {unit.value} value in {text!r}")
    return Reading(found[0], format_quantity(found[0]))


def _breaker(text: str, kind: ValueKind) -> Reading:
    rating = find_breaker_rating(text)
    if rating is not None:
        value = rating.frame if kind is ValueKind.BREAKER_FRAME else rating.trip
        if value is not None:
            return Reading(value, format_quantity(value))
    marker = "F" if kind is ValueKind.BREAKER_FRAME else "T"
    bare = re.findall(rf"({NUMBER_PATTERN})\s*A{marker}?\b", text, flags=re.IGNORECASE)
    values = list(dict.fromkeys(parse_number(n) for n in bare))
    if len(values) == 1:
        quantity = Quantity(value=values[0], unit=BaseUnit.AMPERE)
        return Reading(quantity, format_quantity(quantity))
    return _bad(f"no single breaker {kind.value.split('_')[1]} rating in {text!r}")


def _short_circuit(text: str, kind: ValueKind) -> Reading:
    wanted = _SHORT_CIRCUIT[kind]
    ratings = find_short_circuit_ratings(text)
    if wanted in ratings:
        others = {k for k in ratings if k is not wanted}
        if others:
            return _bad(f"{text!r} states more than one kind of short-circuit rating")
        return Reading(ratings[wanted], format_quantity(ratings[wanted]))
    if ratings:
        named = ", ".join(sorted(k.value for k in ratings))
        return _bad(f"{text!r} is a {named} rating, not {wanted.value}")
    return _one_quantity(text, BaseUnit.AMPERE)


def _voltage_system(text: str) -> Reading:
    system = find_voltage_system(text)
    if system is None:
        return _bad(f"no voltage in {text!r}")
    parts = [format_quantity(system.line_to_line)]
    if system.line_to_neutral is not None:
        parts.append(format_quantity(system.line_to_neutral))
    shown = "/".join(parts) + (f" {system.configuration.value}" if system.configuration else "")
    return Reading(system, shown)


def _standards(text: str) -> frozenset[str]:
    """UL listings plus other named standards (``ISO 8528-5``), each normalized."""
    others = {f"{m['body'].upper()} {m['n'].upper()}" for m in _OTHER_STANDARD.finditer(text)}
    return find_ul_standards(text) | others


def _integer(text: str) -> Reading:
    found = list(dict.fromkeys(int(n) for n in _INTEGER.findall(text)))
    if len(found) != 1:
        return _bad(f"no single whole number in {text!r}")
    return Reading(found[0], str(found[0]))


def read_value(spec: AttributeSpec, text: str) -> Reading:
    """Read ``text`` as the catalog attribute ``spec``."""
    if not text.strip():
        return _bad("blank value")
    kind = spec.kind
    try:
        match kind:
            case ValueKind.BREAKER_FRAME | ValueKind.BREAKER_TRIP:
                return _breaker(text, kind)
            case ValueKind.INTERRUPTING | ValueKind.SCCR | ValueKind.WITHSTAND:
                return _short_circuit(text, kind)
            case ValueKind.PERCENT:
                impedance = find_impedance(text)
                if impedance is not None:
                    return Reading(impedance, format_quantity(impedance))
                return _one_quantity(text, BaseUnit.PERCENT)
            case (
                ValueKind.CURRENT
                | ValueKind.VOLTAGE
                | ValueKind.APPARENT_POWER
                | ValueKind.REAL_POWER
                | ValueKind.FREQUENCY
            ):
                return _one_quantity(text, _EXPECTED_UNIT[kind])
            case ValueKind.VOLTAGE_SYSTEM:
                return _voltage_system(text)
            case ValueKind.PHASE_WIRE:
                phase_wire = find_phase_wire(text)
                if phase_wire is None:
                    return _bad(f"no phase and wire count in {text!r}")
                return Reading(phase_wire, f"{phase_wire.phases}-phase {phase_wire.wires}-wire")
            case ValueKind.NEMA:
                nema = find_nema_enclosure(text)
                return (
                    _bad(f"no NEMA type in {text!r}")
                    if nema is None
                    else Reading(nema, f"NEMA {nema}")
                )
            case ValueKind.STANDARDS:
                standards = _standards(text)
                if not standards:
                    return _bad(f"no standard named in {text!r}")
                return Reading(standards, ", ".join(sorted(standards)))
            case ValueKind.MATERIAL:
                material = find_conductor_material(text)
                if material is None:
                    return _bad(f"no conductor material in {text!r}")
                return Reading(material.value, material.value)
            case ValueKind.WINDING:
                winding = find_winding_configuration(text)
                if winding is None:
                    return _bad(f"no winding configuration in {text!r}")
                return Reading(winding, winding.label())
            case ValueKind.INTEGER:
                return _integer(text)
            case ValueKind.ENUM:
                canonical = spec.canonical_enum(text)
                if canonical is None:
                    return _bad(f"{text!r} is not a known {spec.label.lower()}")
                return Reading(canonical, canonical)
            case ValueKind.TEXT:
                normal = normalize_label(text)
                return Reading(normal, " ".join(text.split()))
    except AmbiguousNotationError as error:
        return _bad(str(error))
    return _bad(f"no reader for kind {kind.value}")


def relative_difference(offered: Decimal, required: Decimal) -> Decimal:
    """``|offered - required|`` as a percentage of ``required``."""
    if required == 0:
        return Decimal(0) if offered == 0 else Decimal("Infinity")
    return abs(offered - required) / required * 100


__all__ = ["Reading", "Value", "read_value", "relative_difference"]
