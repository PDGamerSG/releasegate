from __future__ import annotations

from datetime import date

import pytest

from releasegate_core.enums import Role
from releasegate_synth.documents.review_comments import (
    CommentsLayout,
    ReviewComments,
    ReviewNote,
    render_review_comments,
)
from releasegate_synth.registry import World

from .conftest import pdf_metadata, pdf_text

NOTES = [
    ReviewNote(
        number=1,
        sheet="E-101",
        category="rating",
        text="Confirm the main breaker interrupting rating is 65 kAIC at 480 V.",
    ),
    ReviewNote(number=2, category="editorial", text="Correct the spelling of the site name."),
]


def _comments(world: World, **overrides: object) -> ReviewComments:
    project = world.project("ALPHA")
    fields: dict[str, object] = {
        "project_code": project.code,
        "project_name": project.name,
        "organization": world.organization(project.engineer_id),
        "reviewer": world.people_at(project.engineer_id, Role.ENGINEER_OF_RECORD)[0],
        "reviewed_on": date(2026, 7, 28),
        "submittal_number": "26 23 00-003",
        "revision": "A",
        "package_tag": "SWGR-A",
        "notes": NOTES,
    }
    fields.update(overrides)
    return ReviewComments.model_validate(fields)


def test_layout_a_lists_each_comment_with_its_category(world: World) -> None:
    text = pdf_text(render_review_comments(_comments(world)))
    assert "SUBMITTAL REVIEW COMMENTS" in text
    assert "26 23 00-003 Rev A" in text
    assert "MAKE CORRECTIONS NOTED" in text
    assert "Confirm the main breaker interrupting rating is 65 kAIC at 480 V." in text
    assert "Rating" in text
    assert "Editorial" in text
    assert "General" in text


def test_layout_b_is_a_memo_without_categories(world: World) -> None:
    text = pdf_text(render_review_comments(_comments(world), CommentsLayout.B))
    assert "MEMORANDUM" in text
    assert "1. Sheet E-101: Confirm the main breaker" in text
    assert "2. Correct the spelling of the site name." in text
    assert "Rating" not in text
    assert "Editorial" not in text


def test_metadata_marks_the_document_synthetic(world: World) -> None:
    meta = pdf_metadata(render_review_comments(_comments(world)))
    assert meta["subject"].startswith("Synthetic")


def test_note_numbers_must_be_unique_and_ordered(world: World) -> None:
    with pytest.raises(ValueError, match="unique"):
        _comments(world, notes=[NOTES[0], NOTES[0]])
    with pytest.raises(ValueError, match="order"):
        _comments(world, notes=[NOTES[1], NOTES[0]])


def test_comment_sheets_are_deterministic(world: World) -> None:
    for layout in CommentsLayout:
        assert render_review_comments(_comments(world), layout) == render_review_comments(
            _comments(world), layout
        )
