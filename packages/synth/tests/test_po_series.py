from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from releasegate_synth.documents.po import POLayout, POLine, POStatus, PurchaseOrder
from releasegate_synth.documents.po_series import (
    RevisionChange,
    RevisionError,
    render_series,
    revise,
    revision_series,
)
from releasegate_synth.registry import World

from .conftest import make_order, pdf_text


def _series(world: World) -> list[PurchaseOrder]:
    original = make_order(world)
    return revision_series(
        original,
        [
            RevisionChange(
                issued=date(2026, 7, 6),
                description="Main bus ampacity increase",
                set_attributes={"main_bus_ampacity": "5000 A", "main_breaker_frame": "5000AF"},
            ),
            RevisionChange(
                issued=date(2026, 7, 20),
                description="Interrupting rating increase (issued for review)",
                set_attributes={"interrupting_rating": "100 kAIC"},
                status=POStatus.UNSIGNED,
            ),
            RevisionChange(
                issued=date(2026, 8, 3),
                description="Order placed on hold",
                status=POStatus.ON_HOLD,
                status_reason="Owner reviewing utility service size",
            ),
            RevisionChange(
                issued=date(2026, 8, 17),
                description="Hold released; spare parts deleted",
                remove_attributes=frozenset({"spare_parts"}),
                notes=("Price reduced by USD 4,200.00 for deleted spares.",),
            ),
            RevisionChange(
                issued=date(2026, 9, 1),
                description="Order cancelled",
                status=POStatus.CANCELLED,
                status_reason="Package re-bid under a new order",
            ),
        ],
    )


def test_series_numbers_revisions_and_keeps_history(world: World) -> None:
    series = _series(world)
    assert [o.revision for o in series] == [0, 1, 2, 3, 4, 5]
    assert [o.status for o in series] == [
        POStatus.EXECUTED,
        POStatus.EXECUTED,
        POStatus.UNSIGNED,
        POStatus.ON_HOLD,
        POStatus.EXECUTED,
        POStatus.CANCELLED,
    ]
    assert [e.revision for e in series[-1].history] == [0, 1, 2, 3, 4, 5]
    assert series[2].history[-1].description == "Interrupting rating increase (issued for review)"


def test_attribute_changes_are_applied_and_summarized(world: World) -> None:
    rev1 = _series(world)[1]
    assert rev1.attribute("main_bus_ampacity").value == "5000 A"
    assert rev1.change_summary == [
        "Main bus ampacity changed from 4000 A to 5000 A.",
        "Main breaker frame changed from 4000AF to 5000AF.",
    ]


def test_changes_carry_forward(world: World) -> None:
    series = _series(world)
    assert series[3].attribute("interrupting_rating").value == "100 kAIC"
    assert series[4].attribute("main_bus_ampacity").value == "5000 A"


def test_unsigned_revision_has_no_signature(world: World) -> None:
    rev2 = _series(world)[2]
    assert rev2.signed_by is None
    assert rev2.signed_on is None


def test_hold_and_release(world: World) -> None:
    series = _series(world)
    assert series[3].status_reason == "Owner reviewing utility service size"
    assert series[3].change_summary == ["Order placed on hold"]
    released = series[4]
    assert released.status_reason is None
    assert released.signed_on == date(2026, 8, 17)
    assert "spare_parts" not in {a.key for a in released.attributes}
    assert released.change_summary == [
        "Spare parts deleted (was One spare trip unit per frame size).",
        "Price reduced by USD 4,200.00 for deleted spares.",
    ]


def test_new_attributes_are_added(world: World) -> None:
    original = make_order(world, attributes=make_order(world).attributes[:3])
    revised = revise(
        original,
        RevisionChange(
            issued=date(2026, 7, 1),
            description="Added enclosure requirement",
            set_attributes={"enclosure": "NEMA 3R"},
        ),
    )
    assert revised.attribute("enclosure").value == "NEMA 3R"
    assert revised.change_summary == ["Enclosure added: NEMA 3R."]


def test_line_items_can_be_replaced(world: World) -> None:
    revised = revise(
        make_order(world),
        RevisionChange(
            issued=date(2026, 7, 1),
            description="Repriced",
            lines=(
                POLine(
                    line=1,
                    description="Switchgear lineup",
                    quantity=Decimal(1),
                    unit_price=Decimal(1300000),
                ),
            ),
        ),
    )
    assert revised.total == Decimal(1300000)
    assert revised.change_summary == ["Repriced"]


def test_cancelled_order_cannot_be_revised(world: World) -> None:
    cancelled = _series(world)[-1]
    with pytest.raises(RevisionError, match="cancelled"):
        revise(cancelled, RevisionChange(issued=date(2026, 10, 1), description="Reinstated"))


def test_revision_cannot_go_back_in_time(world: World) -> None:
    with pytest.raises(RevisionError, match="before the previous"):
        revise(make_order(world), RevisionChange(issued=date(2026, 5, 1), description="Back"))


def test_removing_a_missing_attribute_fails(world: World) -> None:
    order = make_order(world, attributes=make_order(world).attributes[:2])
    with pytest.raises(RevisionError, match="does not have"):
        revise(
            order,
            RevisionChange(
                issued=date(2026, 7, 1),
                description="Remove",
                remove_attributes=frozenset({"finish"}),
            ),
        )


def test_unknown_attribute_in_a_change_fails(world: World) -> None:
    with pytest.raises(RevisionError, match="switchgear catalog"):
        revise(
            make_order(world),
            RevisionChange(
                issued=date(2026, 7, 1), description="Bad", set_attributes={"kw_rating": "1 kW"}
            ),
        )


def test_hold_needs_a_reason(world: World) -> None:
    with pytest.raises(ValidationError, match="status_reason"):
        revise(
            make_order(world),
            RevisionChange(issued=date(2026, 7, 1), description="Hold", status=POStatus.ON_HOLD),
        )


@pytest.mark.parametrize("layout", list(POLayout))
def test_rendered_series_shows_every_revision(world: World, layout: POLayout) -> None:
    series = _series(world)
    files = render_series(series, layout)
    assert list(files) == [f"PO-ALPHA-1001_rev{n}.pdf" for n in range(6)]
    for order in series:
        page = pdf_text(files[f"PO-ALPHA-1001_rev{order.revision}.pdf"])
        assert [a.key for a in order.attributes if a.value not in page] == []
        for change in order.change_summary if order.revision else []:
            assert change in page
