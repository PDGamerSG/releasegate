from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from releasegate_core.enums import Disposition, Role
from releasegate_synth.documents.stamp import LEGEND, WORDINGS, ReviewStamp, StampStyle
from releasegate_synth.documents.submittal import SubmittalLayout, SubmittalRevisionEntry
from releasegate_synth.documents.submittal_render import render_submittal
from releasegate_synth.registry import World

from .conftest import make_submittal, pdf_pages, pdf_text


def make_stamp(world: World, **overrides: Any) -> ReviewStamp:
    project = world.project("ALPHA")
    engineer = world.organization(project.engineer_id)
    fields: dict[str, Any] = {
        "organization": engineer,
        "reviewer": world.people_at(engineer.id, Role.ENGINEER_OF_RECORD)[0],
        "reviewed_on": date(2026, 8, 21),
        "disposition": Disposition.APPROVED_AS_NOTED,
        "submittal_number": "26 23 00-003",
        "revision": "A",
    }
    fields.update(overrides)
    return ReviewStamp(**fields)


def test_every_wording_reads_back_as_its_disposition() -> None:
    assert set(WORDINGS) == set(Disposition)
    for disposition, wordings in WORDINGS.items():
        assert LEGEND[disposition] in wordings
        for wording in wordings:
            assert Disposition.parse(wording) is disposition, wording


def test_wording_must_match_the_disposition(world: World) -> None:
    with pytest.raises(ValidationError, match="does not read as approved"):
        make_stamp(world, disposition=Disposition.APPROVED, wording="REVISE AND RESUBMIT")


@pytest.mark.parametrize("style", list(StampStyle))
@pytest.mark.parametrize("disposition", list(Disposition))
@pytest.mark.parametrize(("sheet_revision", "stamp_revision"), [("B", "B"), ("C", "B"), ("1", "1")])
def test_every_disposition_and_revision_combination_renders(
    world: World,
    style: StampStyle,
    disposition: Disposition,
    sheet_revision: str,
    stamp_revision: str,
) -> None:
    submittal = make_submittal(world, revision=sheet_revision)
    stamp = make_stamp(world, disposition=disposition, revision=stamp_revision, style=style)
    for layout in SubmittalLayout:
        first = " ".join(pdf_pages(render_submittal(submittal, layout, stamp))[0].split())
        if style is StampStyle.CHECKBOX:
            assert f"[X] {LEGEND[disposition]}" in first
            assert first.count("[X]") == 1
            assert first.count("[ ]") == len(Disposition) - 1
        else:
            assert LEGEND[disposition] in first
        assert f"Submittal No. 26 23 00-003 Rev {stamp_revision}" in first
        assert f"Reviewed by: {stamp.reviewer.name}" in first
        assert "Role: Engineer of Record" in first


def test_stamp_revision_can_differ_from_the_sheet_revision(world: World) -> None:
    submittal = make_submittal(
        world,
        revision="C",
        issued=date(2026, 9, 2),
        history=[
            SubmittalRevisionEntry(revision="B", issued=date(2026, 8, 1), description="Second"),
            SubmittalRevisionEntry(revision="C", issued=date(2026, 9, 2), description="Third"),
        ],
    )
    stamp = make_stamp(world, disposition=Disposition.APPROVED, revision="B")
    first = " ".join(pdf_pages(render_submittal(submittal, SubmittalLayout.A, stamp))[0].split())
    assert "Rev: C" in first
    assert "Rev B" in first


def test_custom_wording_role_and_dates(world: World) -> None:
    stamp = make_stamp(
        world,
        wording="FURNISH AS CORRECTED",
        role_title="Engineer of Record (delegated)",
        style=StampStyle.SINGLE,
        comments_attached=True,
        ink="blue",
        rotation=-4,
    )
    page = pdf_text(render_submittal(make_submittal(world), SubmittalLayout.B, stamp))
    assert "FURNISH AS CORRECTED" in page
    assert "Role: Engineer of Record (delegated)" in page
    assert "Date: 21 AUG 2026" in page
    assert "SEE ATTACHED REVIEW COMMENTS" in page


def test_checkbox_stamp_uses_iso_dates(world: World) -> None:
    page = pdf_text(render_submittal(make_submittal(world), stamp=make_stamp(world)))
    assert "Date: 2026-08-21" in page


def test_stamp_does_not_hide_attribute_values(world: World) -> None:
    submittal = make_submittal(world)
    for layout in SubmittalLayout:
        page = pdf_text(render_submittal(submittal, layout, make_stamp(world)))
        assert [a.key for a in submittal.attributes if a.value not in page] == []


def test_stamp_appears_on_the_first_page_only(world: World) -> None:
    pages = pdf_pages(render_submittal(make_submittal(world), stamp=make_stamp(world)))
    assert "SHOP DRAWING REVIEW" in pages[0]
    assert all("SHOP DRAWING REVIEW" not in page for page in pages[1:])


def test_stamped_rendering_is_deterministic(world: World) -> None:
    submittal = make_submittal(world)
    stamp = make_stamp(world, rotation=3)
    assert render_submittal(submittal, stamp=stamp) == render_submittal(submittal, stamp=stamp)
