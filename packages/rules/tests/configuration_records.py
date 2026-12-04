"""Builders for match_configuration tests: one synthetic switchgear package."""

from __future__ import annotations

from datetime import date
from typing import Any

from releasegate_core.enums import Disposition
from releasegate_core.policy import Policy
from releasegate_core.records import Grounded, PoRevision, Stamp, SubmittalRevision
from releasegate_rules.configuration import (
    AttributeStatus,
    ConfigurationMatch,
    match_configuration,
)
from releasegate_rules.controlling import resolve_controlling_records

from .conftest import cite, make_policy, make_records

SUBMITTAL = "26 23 00-003"
BASE = {
    "system_voltage": "480Y/277V",
    "main_bus_ampacity": "3200 A",
    "main_breaker_frame": "3200AF",
    "main_breaker_trip": "3200AT",
    "interrupting_rating": "65 kAIC",
    "ul_standard": "UL 1558",
    "section_layout": "Incoming main, four distribution sections",
    "ship_to": "Laydown yard, gate 3",
}
APPROVED = date(2026, 8, 14)


def g[T](value: T, quote: str, doc: str) -> Grounded[T]:
    return Grounded[T](value=value, evidence=cite(quote, doc_id=doc))


def attrs(doc: str, values: dict[str, str]) -> dict[str, Grounded[str]]:
    return {key: g(text, text, doc) for key, text in values.items()}


def po(rev: str, day: date | None, values: dict[str, str], *, executed: bool = True) -> PoRevision:
    doc = f"po-alpha-1001-r{rev}"
    return PoRevision(
        doc_id=doc,
        po_number=g("PO-ALPHA-1001", "PO-ALPHA-1001", doc),
        revision=g(rev, f"Revision {rev}", doc),
        revision_date=g(day, day.isoformat(), doc) if day else None,
        executed=g(executed, "Signed", doc),
        attributes=attrs(doc, values),
    )


def sub(rev: str, day: date, values: dict[str, str]) -> SubmittalRevision:
    doc = f"sub-swgr-a-{rev.lower()}"
    return SubmittalRevision(
        doc_id=doc,
        submittal_number=g(SUBMITTAL, SUBMITTAL, doc),
        revision=g(rev, f"Rev {rev}", doc),
        revision_date=g(day, day.isoformat(), doc),
        attributes=attrs(doc, values),
    )


def stamp(rev: str, day: date | None) -> Stamp:
    doc = f"stamp-{rev.lower()}"
    return Stamp(
        doc_id=doc,
        submittal_number=g(SUBMITTAL, SUBMITTAL, doc),
        applies_to_revision=g(rev, f"Rev {rev}", doc),
        disposition=g(Disposition.APPROVED, "NO EXCEPTIONS TAKEN", doc),
        stamp_date=g(day, day.isoformat(), doc) if day else None,
    )


def with_(values: dict[str, str], **changes: str | None) -> dict[str, str]:
    merged = {**values, **{k: v for k, v in changes.items() if v is not None}}
    return {k: v for k, v in merged.items() if changes.get(k, "") is not None}


def run(
    pos: list[PoRevision],
    subs: list[SubmittalRevision] | None = None,
    stamps: list[Stamp] | None = None,
    policy: Policy | None = None,
    **records: Any,
) -> ConfigurationMatch:
    package = make_records(
        po_revisions=pos,
        submittal_revisions=subs if subs is not None else [sub("B", date(2026, 7, 27), BASE)],
        stamps=stamps if stamps is not None else [stamp("B", APPROVED)],
        **records,
    )
    policy = policy or make_policy()
    controlling = resolve_controlling_records(package, policy)
    return match_configuration(package, controlling, policy)


def status_of(result: ConfigurationMatch, key: str) -> AttributeStatus:
    return next(c.status for c in result.comparisons if c.key == key)


def swgr_a_chain() -> list[PoRevision]:
    """Adversarial case 1: PO Rev 3 raises the main bus after Rev B was approved."""
    return [
        po("0", date(2026, 5, 4), BASE),
        po("1", date(2026, 6, 15), BASE),
        po("2", date(2026, 8, 10), with_(BASE, ship_to="North laydown yard, gate 5")),
        po(
            "3",
            date(2026, 10, 19),
            with_(
                BASE,
                ship_to="North laydown yard, gate 5",
                main_bus_ampacity="4000 A",
                main_breaker_frame="4000AF",
                main_breaker_trip="4000AT",
            ),
        ),
    ]
