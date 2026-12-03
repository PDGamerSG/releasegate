from __future__ import annotations

import io
from datetime import date

import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from releasegate_core.enums import Disposition, Role
from releasegate_synth import handwriting
from releasegate_synth.documents.stamp import LEGEND, ReviewStamp, StampStyle
from releasegate_synth.documents.submittal_render import render_submittal
from releasegate_synth.registry import World
from releasegate_synth.scans import EXPECTED, PHOTO_PRESETS, Severity, photograph

from .conftest import make_submittal, pdf_pages


def _stamp(world: World, **overrides: object) -> ReviewStamp:
    engineer = world.organization(world.project("ALPHA").engineer_id)
    fields: dict[str, object] = {
        "organization": engineer,
        "reviewer": world.people_at(engineer.id, Role.ENGINEER_OF_RECORD)[0],
        "reviewed_on": date(2026, 8, 21),
        "disposition": Disposition.APPROVED_AS_NOTED,
        "submittal_number": "26 23 00-003",
        "revision": "B",
        "handwriting": "messy",
        "handwriting_seed": 5,
    }
    fields.update(overrides)
    return ReviewStamp.model_validate(fields)


def test_photo_presets_get_worse_with_severity() -> None:
    mild, moderate, severe = (PHOTO_PRESETS[s] for s in Severity)
    assert mild.keystone < moderate.keystone < severe.keystone
    assert mild.shading < moderate.shading < severe.shading
    assert mild.blur_radius < moderate.blur_radius < severe.blur_radius
    assert mild.dpi > moderate.dpi > severe.dpi


@pytest.mark.parametrize("severity", list(Severity))
def test_photograph_gives_a_jpeg_and_a_label(world: World, severity: Severity) -> None:
    pdf = render_submittal(make_submittal(world), stamp=_stamp(world))
    photo, label = photograph(pdf, severity, seed=11)
    assert photo[:2] == b"\xff\xd8"
    with Image.open(io.BytesIO(photo)) as image:
        assert image.mode == "RGB"
        assert image.width > image.height
    assert label.kind == "photo"
    assert label.expected == EXPECTED[severity]


def test_photographs_are_deterministic(world: World) -> None:
    pdf = render_submittal(make_submittal(world))
    assert photograph(pdf, Severity.MODERATE, 4)[0] == photograph(pdf, Severity.MODERATE, 4)[0]
    assert photograph(pdf, Severity.MODERATE, 4)[0] != photograph(pdf, Severity.MODERATE, 5)[0]


def test_handwritten_fields_leave_no_text(world: World) -> None:
    stamp = _stamp(world)
    first = " ".join(pdf_pages(render_submittal(make_submittal(world), stamp=stamp))[0].split())
    assert "[X]" not in first
    assert first.count("[ ]") == len(LEGEND)
    assert stamp.reviewer.name not in first
    assert "8/21/26" not in first
    assert "2026-08-21" not in first
    assert "By:" in first
    assert "Submittal No. 26 23 00-003 Rev" in first
    assert "Rev B" not in first


def test_handwriting_is_deterministic_per_seed(world: World) -> None:
    submittal = make_submittal(world)
    one = render_submittal(submittal, stamp=_stamp(world))
    same = render_submittal(submittal, stamp=_stamp(world))
    other = render_submittal(submittal, stamp=_stamp(world, handwriting_seed=6))
    assert one == same
    assert one != other


def test_single_style_keeps_the_printed_disposition(world: World) -> None:
    stamp = _stamp(world, style=StampStyle.SINGLE, handwriting="scribbled")
    first = pdf_pages(render_submittal(make_submittal(world), stamp=stamp))[0]
    assert LEGEND[Disposition.APPROVED_AS_NOTED] in first


def test_initials_and_supported_characters() -> None:
    assert handwriting.initials("Bram Zielinski") == "BZ"
    assert handwriting.supported("8/21/26")
    assert handwriting.supported("REV C")
    assert not handwriting.supported("8:21")


def test_unsupported_characters_are_refused() -> None:
    import random

    canvas = Canvas(io.BytesIO())
    with pytest.raises(ValueError, match="no handwriting glyph"):
        handwriting.write(canvas, "8:21", 0, 0, 10, random.Random(1))
