"""The lead-time range models refuse a result that says more than its quotes support."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from releasegate_core.enums import ClockBasis, PackageType, Role, WeekType
from releasegate_core.evidence import Evidence, Handoff
from releasegate_core.lead_time import (
    MIN_QUOTES_FOR_RANGE,
    LeadTimePoint,
    LeadTimeRange,
    LeadTimeStatus,
    QuotedLeadTime,
)


def cite(doc_id: str, quote: str) -> Evidence:
    return Evidence(
        doc_id=doc_id, sha256=hashlib.sha256(doc_id.encode()).hexdigest(), page=1, quote=quote
    )


def quoted(number: int, low: str = "38", high: str = "44") -> QuotedLeadTime:
    doc = f"quote-{number}"
    return QuotedLeadTime(
        project_id="ALPHA",
        package_id=f"PKG-{number}",
        doc_id=doc,
        min_weeks=Decimal(low),
        max_weeks=Decimal(high),
        reading_confidence=1.0,
        evidence=[cite(doc, f"{low}-{high} weeks")],
    )


def point(weeks: str) -> LeadTimePoint:
    return LeadTimePoint(
        weeks=Decimal(weeks),
        project_id="ALPHA",
        package_id="PKG-1",
        evidence=cite("quote-1", f"{weeks} weeks"),
    )


HANDOFF = Handoff(
    role=Role.PROCUREMENT_MANAGER,
    reason="Only 2 switchgear quotes",
    evidence_needed="3 more supplier quotes",
)


def build(**changes: Any) -> LeadTimeRange:
    fields: dict[str, Any] = {
        "package_type": PackageType.SWITCHGEAR,
        "clock_basis": ClockBasis.FROM_RELEASE,
        "week_type": WeekType.CALENDAR,
        "status": LeadTimeStatus.OK,
        "sample_size": MIN_QUOTES_FOR_RANGE,
        "suppliers": 2,
        "projects": ["ALPHA"],
        "shortest": point("30"),
        "typical_low": point("38"),
        "typical_high": point("44"),
        "plan_for": point("52"),
        "longest": point("52"),
        "confidence": 0.66,
        "confidence_basis": ["sample:5"],
        "summary": "5 switchgear quotes.",
        "quotes": [quoted(n) for n in range(MIN_QUOTES_FOR_RANGE)],
    }
    return LeadTimeRange.model_validate({**fields, **changes})


def needs_human(**changes: Any) -> LeadTimeRange:
    empty = dict.fromkeys(("shortest", "typical_low", "typical_high", "plan_for", "longest"))
    return build(
        **{
            "status": LeadTimeStatus.NEEDS_HUMAN,
            "sample_size": 2,
            "quotes": [quoted(1), quoted(2)],
            "handoff": HANDOFF,
            **empty,
            **changes,
        }
    )


def test_a_complete_range_is_accepted() -> None:
    assert build().status is LeadTimeStatus.OK
    assert needs_human().handoff == HANDOFF


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"plan_for": None}, "must give every point"),
        ({"typical_low": point("46")}, "must be in order"),
        (
            {"sample_size": 4, "quotes": [quoted(n) for n in range(4)]},
            f"at least {MIN_QUOTES_FOR_RANGE} quotes",
        ),
        ({"sample_size": 9}, "must count the quotes listed"),
    ],
)
def test_an_ok_range_must_be_whole_and_ordered(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        build(**changes)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"handoff": None}, "must name a hand-off"),
        ({"longest": point("52")}, "must give no point"),
    ],
)
def test_a_range_without_enough_quotes_gives_no_number(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        needs_human(**changes)


def test_a_quote_cannot_run_backwards_or_lack_a_citation() -> None:
    with pytest.raises(ValidationError, match="must not exceed"):
        quoted(1, low="44", high="38")
    with pytest.raises(ValidationError):
        QuotedLeadTime(
            project_id="ALPHA",
            package_id="PKG-1",
            doc_id="quote-1",
            min_weeks=Decimal("38"),
            max_weeks=Decimal("44"),
            reading_confidence=1.0,
            evidence=[],
        )
