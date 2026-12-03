from __future__ import annotations

from datetime import date

import pymupdf
import pytest

from releasegate_core.enums import PackageType
from releasegate_synth.documents.pdf import SYNTHETIC_NOTICE
from releasegate_synth.documents.po import AttributeValue, POLayout, POStatus, RevisionEntry
from releasegate_synth.documents.po_render import render_po
from releasegate_synth.registry import World

from .conftest import make_order, pdf_text

PACKAGE_TYPES = [t for t in PackageType if t is not PackageType.OTHER]


@pytest.mark.parametrize("layout", list(POLayout))
@pytest.mark.parametrize("package_type", PACKAGE_TYPES)
def test_every_attribute_value_is_in_the_text_layer(
    world: World, package_type: PackageType, layout: POLayout
) -> None:
    order = make_order(world, package_type)
    page = pdf_text(render_po(order, layout))
    missing = [a.key for a in order.attributes if a.value not in page]
    assert missing == []
    assert SYNTHETIC_NOTICE in page


def test_layout_b_is_an_amendment_in_a_different_style(world: World) -> None:
    amended = make_order(
        world,
        revision=2,
        issued=date(2026, 8, 3),
        change_summary=["Main bus ampacity increased from 3000 A to 4000 A."],
        history=[
            RevisionEntry(
                revision=0,
                issued=date(2026, 6, 1),
                description="Original issue",
                status=POStatus.EXECUTED,
            ),
            RevisionEntry(
                revision=1,
                issued=date(2026, 7, 6),
                description="Added factory witness testing",
                status=POStatus.EXECUTED,
            ),
            RevisionEntry(
                revision=2,
                issued=date(2026, 8, 3),
                description="Main bus ampacity increase",
                status=POStatus.EXECUTED,
            ),
        ],
        signed_on=date(2026, 8, 4),
    )
    page = pdf_text(render_po(amended, POLayout.B))
    assert "PURCHASE ORDER AMENDMENT" in page
    assert "Amendment No. 02" in page
    assert "Dated August 3, 2026" in page
    assert "This Amendment No. 02 modifies the Order as follows:" in page
    assert "(1) Main bus ampacity increased from 3000 A to 4000 A." in page
    assert "Amendment 01 July 6, 2026 Added factory witness testing Executed" in page
    assert "Date: August 4, 2026" in page
    assert "2026-08-03" not in page


def test_layout_b_uses_different_labels_than_layout_a(world: World) -> None:
    order = make_order(world)
    layout_a = pdf_text(render_po(order, POLayout.A))
    layout_b = pdf_text(render_po(order, POLayout.B))
    assert "Main bus ampacity" in layout_a
    assert "Main bus ampacity" not in layout_b
    assert "Main bus 4000 A" in layout_b
    assert "Main circuit breaker 4000AF / 4000AT" in layout_b


def test_explicit_labels_are_kept_and_not_combined(world: World) -> None:
    attributes = [
        AttributeValue(key="main_breaker_frame", value="4000AF", label="Main frame"),
        AttributeValue(key="main_breaker_trip", value="3200AT", label="Main trip"),
    ]
    page = pdf_text(render_po(make_order(world, attributes=attributes), POLayout.B))
    assert "Main frame 4000AF" in page
    assert "Main trip 3200AT" in page


@pytest.mark.parametrize(
    ("status", "notice"),
    [
        (POStatus.UNSIGNED, "DRAFT - NOT EXECUTED BY BUYER"),
        (POStatus.ON_HOLD, "NOTICE OF HOLD. Awaiting owner funding approval"),
        (POStatus.CANCELLED, "NOTICE OF CANCELLATION. Scope moved to a different package"),
    ],
)
def test_layout_b_status_notices(world: World, status: POStatus, notice: str) -> None:
    page = pdf_text(render_po(make_order(world, status=status), POLayout.B))
    assert notice in page


def test_layout_b_is_a4_and_deterministic(world: World) -> None:
    order = make_order(world, PackageType.TRANSFORMER)
    data = render_po(order, POLayout.B)
    assert data == render_po(order, POLayout.B)
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        width = doc[0].rect.width
    assert round(width) == 595


def test_layout_b_keeps_acronyms_in_capitals(world: World) -> None:
    page = pdf_text(render_po(make_order(world), POLayout.B))
    assert "O&M manuals Three sets of O&M manuals" in page
    assert "O&m" not in page
