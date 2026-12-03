"""Parsers for electrical equipment notation found in POs and submittals.

Each ``find_*`` function searches free text (a table cell, a line, a paragraph) and
returns a typed value, ``None`` when the notation is absent, or raises
:class:`AmbiguousNotationError` when the text states two different values for the same
thing. Nothing is guessed: a bare "65 kA" is neither an interrupting rating nor an SCCR.

Interrupting rating (kAIC, a device rating), short-circuit current rating (SCCR, an
assembly rating) and bus withstand (bracing) are different fields (SPEC §4.3).
"""

from __future__ import annotations

import re
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from releasegate_core.units import NUMBER_PATTERN, BaseUnit, Quantity, parse_number

_NUM = NUMBER_PATTERN
_SQRT3 = Decimal("1.7320508")


class AmbiguousNotationError(ValueError):
    """Raised when text gives conflicting values for the same notation."""


class _Value(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _amps(number: str, kilo: bool) -> Quantity:
    value = parse_number(number)
    return Quantity(value=value * 1000 if kilo else value, unit=BaseUnit.AMPERE)


def _single[T](found: list[T], what: str, text: str) -> T | None:
    distinct: list[T] = []
    for item in found:
        if item not in distinct:
            distinct.append(item)
    if len(distinct) > 1:
        raise AmbiguousNotationError(f"conflicting {what} in {text!r}")
    return distinct[0] if distinct else None


# --- Breaker frame and trip ---------------------------------------------------------


class BreakerRating(_Value):
    """Breaker frame and trip (sensor or plug) ratings, for example ``4000AF/3200AT``."""

    frame: Quantity
    trip: Quantity | None = None


def _af(name: str) -> str:
    return rf"(?P<{name}>{_NUM})\s*A\s*F\b"


def _at(name: str) -> str:
    return rf"(?P<{name}>{_NUM})\s*A\s*T\b"


_FRAME_TRIP_RE = re.compile(_af("frame") + r"\s*(?:/|,|\s)\s*" + _at("trip"), re.IGNORECASE)
_TRIP_FRAME_RE = re.compile(_at("trip") + r"\s*(?:/|,|\s)\s*" + _af("frame"), re.IGNORECASE)
_WORDS_RE = re.compile(
    rf"(?P<frame>{_NUM})\s*A\s+frame\s*(?:/|,|with|and)?\s*(?P<trip>{_NUM})\s*A\s+trip\b",
    re.IGNORECASE,
)
_FRAME_ONLY_RE = re.compile(_af("frame"), re.IGNORECASE)


def find_breaker_rating(text: str) -> BreakerRating | None:
    found: list[BreakerRating] = []
    consumed = text
    for pattern in (_FRAME_TRIP_RE, _TRIP_FRAME_RE, _WORDS_RE):
        for match in pattern.finditer(consumed):
            found.append(
                BreakerRating(frame=_amps(match["frame"], False), trip=_amps(match["trip"], False))
            )
        consumed = pattern.sub(" ", consumed)
    if not found:
        found.extend(
            BreakerRating(frame=_amps(m["frame"], False)) for m in _FRAME_ONLY_RE.finditer(consumed)
        )
    rating = _single(found, "breaker ratings", text)
    if rating is not None and rating.trip is not None and rating.trip > rating.frame:
        raise AmbiguousNotationError(f"trip exceeds frame in {text!r}")
    return rating


# --- Short-circuit ratings ----------------------------------------------------------


class ShortCircuitKind(StrEnum):
    INTERRUPTING = "interrupting"
    """kAIC: interrupting rating of a device such as a breaker."""
    SCCR = "sccr"
    """Short-circuit current rating of an assembly."""
    WITHSTAND = "withstand"
    """Bus bracing or short-time withstand rating."""


_KA = rf"(?P<num>{_NUM})\s*(?P<kilo>k)?\s*A"
_SC_PATTERNS: list[tuple[ShortCircuitKind, re.Pattern[str]]] = [
    (ShortCircuitKind.INTERRUPTING, re.compile(rf"{_KA}\s*\(?\s*(?:A\s*)?I\s*C\b", re.IGNORECASE)),
    (ShortCircuitKind.INTERRUPTING, re.compile(rf"(?P<num>{_NUM})\s*AIC\b", re.IGNORECASE)),
    (
        ShortCircuitKind.INTERRUPTING,
        re.compile(rf"\binterrupting(?:\s+rating)?\s*[:=]?\s*{_KA}\b", re.IGNORECASE),
    ),
    (
        ShortCircuitKind.INTERRUPTING,
        re.compile(rf"\bAIC\s*(?:rating)?\s*[:=]?\s*{_KA}\b", re.IGNORECASE),
    ),
    (ShortCircuitKind.SCCR, re.compile(rf"{_KA}\s*\(?\s*SCCR\b", re.IGNORECASE)),
    (
        ShortCircuitKind.SCCR,
        re.compile(rf"\bSCCR\)?\s*(?:rating)?\s*[:=]?\s*{_KA}\b", re.IGNORECASE),
    ),
    (
        ShortCircuitKind.SCCR,
        re.compile(
            rf"\bshort[-\s]circuit\s+current\s+rating\s*(?:\(SCCR\))?\s*[:=]?\s*{_KA}\b",
            re.IGNORECASE,
        ),
    ),
    (
        ShortCircuitKind.WITHSTAND,
        re.compile(rf"{_KA}\s*(?:bus\s+)?(?:bracing|braced|withstand)\b", re.IGNORECASE),
    ),
    (
        ShortCircuitKind.WITHSTAND,
        re.compile(
            rf"\b(?:bus\s+)?(?:bracing|braced(?:\s+for)?|short[-\s]time\s+withstand)\s*[:=]?\s*{_KA}\b",
            re.IGNORECASE,
        ),
    ),
]


def find_short_circuit_ratings(text: str) -> dict[ShortCircuitKind, Quantity]:
    """Return every qualified short-circuit rating in the text, keyed by kind."""
    found: dict[ShortCircuitKind, list[Quantity]] = {}
    for kind, pattern in _SC_PATTERNS:
        for match in pattern.finditer(text):
            kilo = bool(match.groupdict().get("kilo"))
            found.setdefault(kind, []).append(_amps(match["num"], kilo))
    result: dict[ShortCircuitKind, Quantity] = {}
    for kind, values in found.items():
        value = _single(values, f"{kind.value} ratings", text)
        if value is not None:
            result[kind] = value
    return result


# --- Voltage system -----------------------------------------------------------------


class SystemConfiguration(StrEnum):
    WYE = "wye"
    DELTA = "delta"


class VoltageSystem(_Value):
    line_to_line: Quantity
    line_to_neutral: Quantity | None = None
    configuration: SystemConfiguration | None = None


_VOLT_PAIR_RE = re.compile(
    rf"(?P<ll>{_NUM})\s*(?P<llk>k)?\s*(?:V(?:AC)?)?\s*(?P<y>Y)?\s*/\s*(?P<ln>{_NUM})\s*(?P<lnk>k)?\s*V(?:AC)?\b",
    re.IGNORECASE,
)
_VOLT_SINGLE_RE = re.compile(rf"(?P<ll>{_NUM})\s*(?P<llk>k)?\s*V(?:AC)?\b", re.IGNORECASE)
_DELTA_RE = re.compile(r"\bdelta\b|Δ", re.IGNORECASE)
_WYE_RE = re.compile(r"\bwye\b|\bgrounded\s+Y\b", re.IGNORECASE)


def _volts(number: str, kilo: str | None) -> Quantity:
    value = parse_number(number)
    return Quantity(value=value * 1000 if kilo else value, unit=BaseUnit.VOLT)


def find_voltage_system(text: str) -> VoltageSystem | None:
    pairs = [
        (m, _volts(m["ll"], m["llk"]), _volts(m["ln"], m["lnk"]))
        for m in _VOLT_PAIR_RE.finditer(text)
    ]
    systems: list[VoltageSystem] = []
    for match, ll, ln in pairs:
        ratio = ll.value / ln.value if ln.value else Decimal(0)
        is_wye = bool(match["y"]) or abs(ratio - _SQRT3) / _SQRT3 < Decimal("0.01")
        systems.append(
            VoltageSystem(
                line_to_line=ll,
                line_to_neutral=ln,
                configuration=SystemConfiguration.WYE if is_wye else None,
            )
        )
    if not systems:
        remaining = _VOLT_PAIR_RE.sub(" ", text)
        configuration = None
        if _DELTA_RE.search(remaining):
            configuration = SystemConfiguration.DELTA
        elif _WYE_RE.search(remaining):
            configuration = SystemConfiguration.WYE
        systems.extend(
            VoltageSystem(line_to_line=_volts(m["ll"], m["llk"]), configuration=configuration)
            for m in _VOLT_SINGLE_RE.finditer(remaining)
        )
    return _single(systems, "voltages", text)


# --- Phases and wires ---------------------------------------------------------------


class PhaseWire(_Value):
    phases: int
    wires: int


_PHASE_WIRE_RE = re.compile(
    r"(?P<ph>[13])\s*[-\s]?\s*(?:PH|phase|Ø|Φ|P)\b\s*,?\s*(?P<w>[2-4])\s*[-\s]?\s*(?:W|wire)\b",
    re.IGNORECASE,
)
_PHASE_WIRE_COMPACT_RE = re.compile(r"\b(?P<ph>[13])P(?P<w>[2-4])W\b", re.IGNORECASE)


def find_phase_wire(text: str) -> PhaseWire | None:
    found = [
        PhaseWire(phases=int(m["ph"]), wires=int(m["w"]))
        for pattern in (_PHASE_WIRE_RE, _PHASE_WIRE_COMPACT_RE)
        for m in pattern.finditer(text)
    ]
    return _single(found, "phase and wire counts", text)


# --- Enclosure ----------------------------------------------------------------------

NEMA_TYPES = frozenset(
    {"1", "2", "3", "3R", "3S", "3X", "3RX", "3SX", "4", "4X", "5", "6", "6P", "12", "12K", "13"}
)
_NEMA_RE = re.compile(r"\bNEMA\s*[-\s]?\s*(?:type\s*)?(?P<t>\d{1,2}[A-Z]{0,2})\b", re.IGNORECASE)
_TYPE_RE = re.compile(r"\btype\s+(?P<t>\d{1,2}[A-Z]{0,2})\s+enclosure\b", re.IGNORECASE)


def find_nema_enclosure(text: str) -> str | None:
    """Return a NEMA enclosure type such as ``"3R"``. Unknown types raise."""
    found: list[str] = []
    for pattern in (_NEMA_RE, _TYPE_RE):
        for match in pattern.finditer(text):
            nema_type = match["t"].upper()
            if nema_type not in NEMA_TYPES:
                raise AmbiguousNotationError(f"unknown NEMA type {nema_type!r} in {text!r}")
            found.append(nema_type)
    return _single(found, "enclosure types", text)


# --- UL listing ---------------------------------------------------------------------

_UL_RE = re.compile(r"\bUL\s*[-\s]?\s*(?P<n>\d{2,5})\b", re.IGNORECASE)


def find_ul_standards(text: str) -> frozenset[str]:
    """Return every UL standard named, normalized as ``"UL 891"``."""
    return frozenset(f"UL {m['n']}" for m in _UL_RE.finditer(text))


# --- Conductor material -------------------------------------------------------------


class ConductorMaterial(StrEnum):
    COPPER = "copper"
    ALUMINUM = "aluminum"


_COPPER_RE = re.compile(r"\bcopper\b|\bCu\b", re.IGNORECASE)
_ALUMINUM_RE = re.compile(r"\balumin(?:um|ium)\b|\bAl\b", re.IGNORECASE)


def find_conductor_material(text: str) -> ConductorMaterial | None:
    copper = bool(_COPPER_RE.search(text))
    aluminum = bool(_ALUMINUM_RE.search(text))
    if copper and aluminum:
        raise AmbiguousNotationError(f"both copper and aluminum named in {text!r}")
    if copper:
        return ConductorMaterial.COPPER
    if aluminum:
        return ConductorMaterial.ALUMINUM
    return None


# --- Transformer impedance and windings ---------------------------------------------

_IMPEDANCE_RES = [
    re.compile(rf"(?P<n>{_NUM})\s*%\s*(?:Z|imp(?:edance)?)\b", re.IGNORECASE),
    re.compile(rf"(?:%\s*Z|\bZ|\bimpedance)\s*[:=]?\s*(?P<n>{_NUM})\s*%?", re.IGNORECASE),
]


def find_impedance(text: str) -> Quantity | None:
    found = [
        Quantity(value=parse_number(m["n"]), unit=BaseUnit.PERCENT)
        for pattern in _IMPEDANCE_RES
        for m in pattern.finditer(text)
    ]
    return _single(found, "impedances", text)


class WindingConfiguration(_Value):
    primary: SystemConfiguration
    secondary: SystemConfiguration

    def label(self) -> str:
        return f"{self.primary.value}-{self.secondary.value}"


_WINDING_WORDS_RE = re.compile(
    r"\b(?P<p>delta|wye|Δ|Y)\s*(?:-|/|\u2013|to)\s*(?P<s>delta|wye|Δ|Y)(?:\s*\(?grounded\)?)?\b",
    re.IGNORECASE,
)
_WINDING_VECTOR_RE = re.compile(r"\b(?P<p>D|YN|Y)\s*(?P<s>d|yn|y|zn|z)\s*\d{0,2}\b")


def _config(token: str) -> SystemConfiguration | None:
    lowered = token.lower()
    if lowered in {"delta", "δ", "d"} or token == "Δ":
        return SystemConfiguration.DELTA
    if lowered in {"wye", "y", "yn"}:
        return SystemConfiguration.WYE
    return None


def find_winding_configuration(text: str) -> WindingConfiguration | None:
    found: list[WindingConfiguration] = []
    for pattern in (_WINDING_WORDS_RE, _WINDING_VECTOR_RE):
        for match in pattern.finditer(text):
            primary, secondary = _config(match["p"]), _config(match["s"])
            if primary is not None and secondary is not None:
                found.append(WindingConfiguration(primary=primary, secondary=secondary))
    return _single(found, "winding configurations", text)
