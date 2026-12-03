from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from releasegate_core.enums import ClockBasis, PackageType, Role, WeekType
from releasegate_synth.documents.po import POLine
from releasegate_synth.documents.quote import (
    BASIS_WORDINGS,
    EN_DASH,
    LeadTime,
    Quote,
    QuoteLayout,
    render_quote,
)
from releasegate_synth.registry import World

from .conftest import pdf_text


def make_quote(world: World, lead_time: LeadTime, **overrides: Any) -> Quote:
    project = world.project("ALPHA")
    vendor = world.manufacturers()[1]
    contractor = world.organization(project.contractor_id)
    fields: dict[str, Any] = {
        "number": "Q-26-0418",
        "issued": date(2026, 4, 2),
        "valid_until": date(2026, 6, 30),
        "vendor": vendor,
        "vendor_contact": world.people_at(vendor.id)[0],
        "customer": contractor,
        "customer_contact": world.people_at(contractor.id, Role.BUYER)[0],
        "project_name": project.name,
        "package_tag": "XFMR-2",
        "package_type": PackageType.TRANSFORMER,
        "package_title": "2500 kVA pad-mounted transformer",
        "lines": [
            POLine(
                line=1,
                description="2500 kVA transformer",
                quantity=Decimal(2),
                unit_price=Decimal(184000),
            )
        ],
        "lead_time": lead_time,
        "transit_days": 12,
        "factory_calendar_note": "Factory closed 21 December to 4 January.",
    }
    fields.update(overrides)
    return Quote(**fields)


def test_each_basis_has_three_distinct_wordings() -> None:
    for basis, wordings in BASIS_WORDINGS.items():
        assert len(set(wordings)) == 3, basis


@pytest.mark.parametrize("basis", list(ClockBasis))
@pytest.mark.parametrize("wording", [0, 1, 2])
@pytest.mark.parametrize("layout", list(QuoteLayout))
def test_lead_time_wording_is_in_the_text_layer(
    world: World, basis: ClockBasis, wording: int, layout: QuoteLayout
) -> None:
    lead = LeadTime(
        min_weeks=38, max_weeks=44, basis=basis, week_type=WeekType.CALENDAR, wording=wording
    )
    page = pdf_text(render_quote(make_quote(world, lead), layout))
    assert lead.text() in page
    assert "Factory closed 21 December to 4 January." in page


def test_lead_time_texts() -> None:
    def text(basis: ClockBasis, week_type: WeekType, wording: int) -> str:
        return LeadTime(
            min_weeks=38, max_weeks=44, basis=basis, week_type=week_type, wording=wording
        ).text()

    assert text(ClockBasis.ARO, WeekType.CALENDAR, 0) == "38-44 calendar weeks ARO"
    assert (
        text(ClockBasis.FROM_DRAWING_APPROVAL, WeekType.WORKING, 1)
        == "38 to 44 business weeks from return of approved submittals"
    )
    assert (
        text(ClockBasis.FROM_RELEASE, WeekType.CALENDAR, 2)
        == f"38{EN_DASH}44 weeks (calendar) after receipt of release to manufacture"
    )
    assert text(ClockBasis.UNSTATED, WeekType.UNSTATED, 0) == "38-44 weeks"
    assert text(ClockBasis.UNSTATED, WeekType.UNSTATED, 1) == "Estimated 38 to 44 wks"
    single = LeadTime(min_weeks=40, max_weeks=40, basis=ClockBasis.ARO, week_type=WeekType.CALENDAR)
    assert single.text() == "40 calendar weeks ARO"


def test_silent_transit_is_printed_as_unknown(world: World) -> None:
    lead = LeadTime(min_weeks=30, max_weeks=34, basis=ClockBasis.ARO, week_type=WeekType.CALENDAR)
    quote = make_quote(world, lead, transit_days=None)
    assert "Not included; to be confirmed" in pdf_text(render_quote(quote, QuoteLayout.A))
    assert "transit time will be confirmed" in pdf_text(render_quote(quote, QuoteLayout.B))


def test_range_must_be_ordered() -> None:
    with pytest.raises(ValidationError, match="below min_weeks"):
        LeadTime(min_weeks=44, max_weeks=38, basis=ClockBasis.ARO, week_type=WeekType.CALENDAR)


def test_quote_rendering_is_deterministic(world: World) -> None:
    lead = LeadTime(min_weeks=30, max_weeks=34, basis=ClockBasis.ARO, week_type=WeekType.CALENDAR)
    quote = make_quote(world, lead)
    for layout in QuoteLayout:
        assert render_quote(quote, layout) == render_quote(quote, layout)
