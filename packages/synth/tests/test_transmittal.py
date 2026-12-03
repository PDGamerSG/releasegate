from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from releasegate_core.enums import Role
from releasegate_synth.documents.pdf import SYNTHETIC_NOTICE
from releasegate_synth.documents.transmittal import (
    PURPOSE_WORDS,
    Transmittal,
    TransmittalItem,
    TransmittalLayout,
    TransmittalPurpose,
    render_transmittal,
)
from releasegate_synth.registry import World

from .conftest import pdf_text


def make_transmittal(world: World, **overrides: Any) -> Transmittal:
    project = world.project("ALPHA")
    contractor = world.organization(project.contractor_id)
    engineer = world.organization(project.engineer_id)
    fields: dict[str, Any] = {
        "number": "TR-0042",
        "sent": date(2026, 8, 21),
        "project_code": project.code,
        "project_name": project.name,
        "sender_org": engineer,
        "sender": world.people_at(engineer.id, Role.ENGINEER_OF_RECORD)[0],
        "recipient_org": contractor,
        "recipient": world.people_at(contractor.id, Role.DOCUMENT_CONTROLLER)[0],
        "purpose": TransmittalPurpose.REVIEWED,
        "items": [
            TransmittalItem(
                reference="26 23 00-003",
                revision="B",
                description="SWGR-A shop drawings",
                action="Make corrections noted",
            ),
            TransmittalItem(
                reference="26 23 00-004", revision="0", description="SWGR-A product data", copies=2
            ),
        ],
        "remarks": ("Comment 3 on sheet E-102 must be closed before release.",),
        "copies_to": (world.people_at(contractor.id, Role.PROJECT_MANAGER)[0],),
        "response_due": date(2026, 9, 4),
    }
    fields.update(overrides)
    return Transmittal(**fields)


@pytest.mark.parametrize("layout", list(TransmittalLayout))
def test_items_dates_and_parties_are_in_the_text_layer(
    world: World, layout: TransmittalLayout
) -> None:
    transmittal = make_transmittal(world)
    page = pdf_text(render_transmittal(transmittal, layout))
    for item in transmittal.items:
        assert item.reference in page
        assert item.description in page
    assert "Make corrections noted" in page
    assert transmittal.sender.name in page
    assert transmittal.recipient.name in page
    assert "Comment 3 on sheet E-102 must be closed before release." in page
    assert SYNTHETIC_NOTICE in page


def test_layout_a_ticks_exactly_the_purpose(world: World) -> None:
    for purpose in TransmittalPurpose:
        page = pdf_text(render_transmittal(make_transmittal(world, purpose=purpose)))
        assert f"[X] {PURPOSE_WORDS[purpose]}" in page
        assert page.count("[X]") == 1


def test_layout_a_uses_iso_dates_and_layout_b_long_dates(world: World) -> None:
    transmittal = make_transmittal(world)
    page_a = pdf_text(render_transmittal(transmittal, TransmittalLayout.A))
    page_b = pdf_text(render_transmittal(transmittal, TransmittalLayout.B))
    assert "Date sent 2026-08-21" in page_a
    assert "Date: 21 August 2026" in page_b
    assert "Please respond by 4 September 2026." in page_b
    assert "1. 26 23 00-003 revision B: SWGR-A shop drawings" in page_b
    assert "Action taken: Make corrections noted" in page_b
    assert "(2 copies)" in page_b


def test_rendering_is_deterministic(world: World) -> None:
    transmittal = make_transmittal(world)
    for layout in TransmittalLayout:
        assert render_transmittal(transmittal, layout) == render_transmittal(transmittal, layout)
