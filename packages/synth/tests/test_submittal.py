from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from releasegate_core.enums import PackageType
from releasegate_synth.documents.pdf import SYNTHETIC_NOTICE
from releasegate_synth.documents.po import AttributeValue
from releasegate_synth.documents.submittal import Sheet, SubmittalLayout, SubmittalRevisionEntry
from releasegate_synth.documents.submittal_render import render_submittal
from releasegate_synth.registry import World

from .conftest import make_submittal, pdf_pages, pdf_text

PACKAGE_TYPES = [t for t in PackageType if t is not PackageType.OTHER]


@pytest.mark.parametrize("layout", list(SubmittalLayout))
@pytest.mark.parametrize("package_type", PACKAGE_TYPES)
def test_every_attribute_value_is_in_the_text_layer(
    world: World, package_type: PackageType, layout: SubmittalLayout
) -> None:
    submittal = make_submittal(world, package_type)
    page = pdf_text(render_submittal(submittal, layout))
    assert [a.key for a in submittal.attributes if a.value not in page] == []
    assert SYNTHETIC_NOTICE in page


@pytest.mark.parametrize("revision", ["A", "B", "C", "0", "1", "2"])
def test_revision_names_appear_in_the_title_block(world: World, revision: str) -> None:
    pages = pdf_pages(render_submittal(make_submittal(world, revision=revision)))
    assert len(pages) >= 3
    for page in pages:
        assert f"Rev: {revision}" in page


def test_title_block_names_each_sheet(world: World) -> None:
    pages = pdf_pages(render_submittal(make_submittal(world)))
    assert "Sheet: COVER" in pages[0]
    assert "Sheet: E-101" in pages[1]
    assert "Sheet: E-102" in pages[2]
    assert "FRONT ELEVATION" in pages[2]


def test_cover_lists_sheets_deviations_and_history(world: World) -> None:
    submittal = make_submittal(
        world,
        revision="B",
        issued=date(2026, 8, 20),
        deviations=("Bus bracing offered at 85 kA in place of 65 kA.",),
        history=[
            SubmittalRevisionEntry(
                revision="A", issued=date(2026, 7, 14), description="First issue"
            ),
            SubmittalRevisionEntry(
                revision="B", issued=date(2026, 8, 20), description="Revised per review comments"
            ),
        ],
    )
    cover = " ".join(pdf_pages(render_submittal(submittal))[0].split())
    assert "SHOP DRAWING SUBMITTAL" in cover
    assert "E-102 Construction and options" in cover
    assert "1. Bus bracing offered at 85 kA in place of 65 kA." in cover
    assert "A 2026-07-14 First issue" in cover
    assert "B 2026-08-20 Revised per review comments" in cover


def test_layout_b_style(world: World) -> None:
    page = pdf_text(render_submittal(make_submittal(world, revision="2"), SubmittalLayout.B))
    assert "TECHNICAL DATA SUBMITTAL" in page
    assert "26 23 00-003 / Revision 2" in page
    assert "Data sheet E-101: Ratings and general data" in page
    assert "14-Jul-2026" in page
    assert "No deviations from the specification are taken." in page


def test_rendering_is_deterministic(world: World) -> None:
    submittal = make_submittal(world)
    for layout in SubmittalLayout:
        assert render_submittal(submittal, layout) == render_submittal(submittal, layout)


def test_conflicting_values_across_sheets_are_rejected(world: World) -> None:
    with pytest.raises(ValidationError, match="different values"):
        make_submittal(
            world,
            sheets=[
                Sheet(
                    number="E-1", title="A", attributes=[AttributeValue(key="sccr", value="65 kA")]
                ),
                Sheet(
                    number="E-2", title="B", attributes=[AttributeValue(key="sccr", value="85 kA")]
                ),
            ],
        )


def test_history_must_end_with_this_revision(world: World) -> None:
    first = SubmittalRevisionEntry(revision="A", issued=date(2026, 7, 14), description="First")
    with pytest.raises(ValidationError, match="last history entry"):
        make_submittal(world, revision="B", history=[first])


def test_attributes_property_lists_each_key_once(world: World) -> None:
    submittal = make_submittal(world)
    keys = [a.key for a in submittal.attributes]
    assert len(keys) == len(set(keys)) == 22
