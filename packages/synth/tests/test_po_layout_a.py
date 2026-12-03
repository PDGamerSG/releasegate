from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import PackageType
from releasegate_synth.documents.pdf import SYNTHETIC_NOTICE
from releasegate_synth.documents.po import AttributeValue, POLayout, POStatus, RevisionEntry
from releasegate_synth.documents.po_render import render_po
from releasegate_synth.presets import PRESETS
from releasegate_synth.registry import World

from .conftest import make_order, pdf_metadata, pdf_text

PACKAGE_TYPES = [t for t in PackageType if t is not PackageType.OTHER]


def test_presets_use_catalog_keys() -> None:
    for package_type, values in PRESETS.items():
        assert set(values) <= set(load_catalog(package_type).keys()), package_type


@pytest.mark.parametrize("package_type", PACKAGE_TYPES)
def test_every_attribute_value_is_in_the_text_layer(
    world: World, package_type: PackageType
) -> None:
    order = make_order(world, package_type)
    page = pdf_text(render_po(order, POLayout.A))
    for attribute in order.attributes:
        assert attribute.value in page, attribute.key
        assert order.label_for(attribute) in page, attribute.key


def test_header_revision_history_and_signature_are_printed(world: World) -> None:
    order = make_order(world)
    page = pdf_text(render_po(order))
    assert "PURCHASE ORDER" in page
    assert "PO-ALPHA-1001" in page
    assert "Revision 0" in page
    assert "2026-06-01" in page
    assert "Original issue" in page
    assert order.vendor.name in page
    assert order.signed_by is not None
    assert f"/s/ {order.signed_by.name}" in page
    assert "USD 1,268,500.00" in page
    assert SYNTHETIC_NOTICE in page


@pytest.mark.parametrize(
    ("status", "banner"),
    [
        (POStatus.UNSIGNED, "UNSIGNED - NOT EXECUTED"),
        (POStatus.ON_HOLD, "ON HOLD: Awaiting owner funding approval"),
        (POStatus.CANCELLED, "CANCELLED: Scope moved to a different package"),
    ],
)
def test_status_banners(world: World, status: POStatus, banner: str) -> None:
    page = pdf_text(render_po(make_order(world, status=status)))
    assert banner in page
    if status is POStatus.UNSIGNED:
        assert "(not signed)" in page


def test_rendering_is_deterministic(world: World) -> None:
    order = make_order(world)
    assert render_po(order) == render_po(order)


def test_pdf_metadata_marks_the_document_synthetic(world: World) -> None:
    metadata = pdf_metadata(render_po(make_order(world)))
    assert "synthetic" in metadata["keywords"].lower()
    assert "Synthetic" in metadata["subject"]


def test_ofci_supply_is_printed(world: World) -> None:
    page = pdf_text(render_po(make_order(world, ofci=True)))
    assert "Owner-furnished, contractor-installed (OFCI)" in page


def test_explicit_label_overrides_the_catalog_label(world: World) -> None:
    attributes = [AttributeValue(key="interrupting_rating", value="65 kAIC", label="AIC rating")]
    page = pdf_text(render_po(make_order(world, attributes=attributes)))
    assert "AIC rating" in page


def test_unknown_attribute_is_rejected(world: World) -> None:
    with pytest.raises(ValidationError, match="not in the switchgear catalog"):
        make_order(world, attributes=[AttributeValue(key="kva_rating", value="2500 kVA")])


def test_executed_revision_needs_a_signature(world: World) -> None:
    with pytest.raises(ValidationError, match="needs a signature"):
        make_order(world, signed_by=None, signed_on=None)


def test_unsigned_revision_cannot_be_signed(world: World) -> None:
    order = make_order(world)
    with pytest.raises(ValidationError, match="cannot carry a signature"):
        make_order(
            world,
            status=POStatus.UNSIGNED,
            signed_by=order.signed_by,
            signed_on=order.signed_on,
            history=[
                RevisionEntry(
                    revision=0,
                    issued=date(2026, 6, 1),
                    description="Original issue",
                    status=POStatus.UNSIGNED,
                )
            ],
        )


def test_history_must_end_with_this_revision(world: World) -> None:
    with pytest.raises(ValidationError, match="last history entry"):
        make_order(world, revision=1)
