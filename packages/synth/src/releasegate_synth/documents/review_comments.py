"""Review comment sheets issued with an "approved as noted" disposition.

Each comment is a separate item, and project policy decides which comments block release
(SPEC §4.6), usually by category and sometimes by keyword. Layout A is a comment log table
that prints a category for each comment. Layout B is a memo with numbered paragraphs and
no categories, so a reader has to judge each comment from its wording.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Spacer

from releasegate_core.enums import Disposition
from releasegate_synth.documents.pdf import HELVETICA, TIMES, Styles, available_width, render_pdf
from releasegate_synth.documents.stamp import WORDINGS
from releasegate_synth.registry import SyntheticOrganization, SyntheticPerson

NoteCategory = Literal[
    "configuration",
    "rating",
    "dimensional",
    "safety",
    "coordination",
    "code",
    "documentation",
    "editorial",
    "nameplate",
]
"""The comment categories that project policies classify as blocking or not."""

CATEGORY_WORDS: dict[str, str] = {
    "configuration": "Configuration",
    "rating": "Rating",
    "dimensional": "Dimensions",
    "safety": "Safety",
    "coordination": "Coordination",
    "code": "Code compliance",
    "documentation": "Documentation",
    "editorial": "Editorial",
    "nameplate": "Nameplate",
}


class CommentsLayout(StrEnum):
    A = "a"
    """Comment log table with a category column (Letter, Helvetica)."""
    B = "b"
    """Memo with numbered paragraphs and no categories (A4, Times)."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ReviewNote(_Model):
    number: Annotated[int, Field(ge=1)]
    text: Annotated[str, Field(min_length=1)]
    category: NoteCategory
    sheet: str | None = None
    """The sheet the comment applies to, if it names one."""


class ReviewComments(_Model):
    synthetic: Literal[True] = True
    project_code: str
    project_name: str
    organization: SyntheticOrganization
    reviewer: SyntheticPerson
    reviewed_on: date
    submittal_number: Annotated[str, Field(min_length=1)]
    revision: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,3}$")]
    package_tag: str
    disposition: Disposition = Disposition.APPROVED_AS_NOTED
    notes: Annotated[list[ReviewNote], Field(min_length=1)]

    @model_validator(mode="after")
    def _numbered(self) -> Self:
        numbers = [note.number for note in self.notes]
        if len(set(numbers)) != len(numbers):
            raise ValueError("review note numbers must be unique")
        if numbers != sorted(numbers):
            raise ValueError("review notes must be in number order")
        return self


def _wording(disposition: Disposition) -> str:
    return WORDINGS[disposition][0]


def _layout_a(comments: ReviewComments) -> bytes:
    styles = Styles(HELVETICA, base_size=9)
    width = available_width(LETTER)
    story: list[Flowable] = [
        styles.para(comments.organization.name, size=13, bold=True),
        styles.para("SUBMITTAL REVIEW COMMENTS", size=14, bold=True, space_after=6),
        styles.grid_table(
            [
                ["Project", f"{comments.project_code} - {comments.project_name}"],
                ["Submittal", f"{comments.submittal_number} Rev {comments.revision}"],
                ["Equipment", comments.package_tag],
                ["Action", _wording(comments.disposition)],
                ["Reviewed by", f"{comments.reviewer.name}, {comments.reviewer.title}"],
                ["Date", comments.reviewed_on.isoformat()],
            ],
            [width * 0.2, width * 0.8],
            header=False,
        ),
        Spacer(1, 5 * mm),
        styles.grid_table(
            [["No.", "Sheet", "Type", "Comment", "Contractor response"]]
            + [
                [
                    str(note.number),
                    note.sheet or "General",
                    CATEGORY_WORDS[note.category],
                    note.text,
                    "",
                ]
                for note in comments.notes
            ],
            [width * 0.07, width * 0.11, width * 0.15, width * 0.45, width * 0.22],
        ),
        Spacer(1, 4 * mm),
        styles.para(
            "Respond to each comment. Comments are closed only by the reviewer in writing.",
            size=8,
        ),
    ]
    return render_pdf(
        story,
        title=f"Review comments {comments.submittal_number} Rev {comments.revision}",
        author=comments.organization.name,
        subject=f"Synthetic review comments for {comments.package_tag}",
        page_size=LETTER,
        fonts=HELVETICA,
    )


def _layout_b(comments: ReviewComments) -> bytes:
    styles = Styles(TIMES, base_size=10.5)
    day = comments.reviewed_on
    story: list[Flowable] = [
        styles.para(comments.organization.name, size=13, bold=True, space_after=8),
        styles.para("MEMORANDUM", size=12, bold=True, space_after=6),
        styles.para(f"Date: {day.day} {day:%B} {day.year}"),
        styles.para(f"Project: {comments.project_name}"),
        styles.para(
            f"Re: Shop drawing review, submittal {comments.submittal_number}, "
            f"revision {comments.revision} ({comments.package_tag})",
            space_after=6,
        ),
        styles.para(
            f'The submittal is returned marked "{_wording(comments.disposition)}". '
            "Our comments are listed below.",
            space_after=6,
        ),
    ]
    for note in comments.notes:
        where = f"Sheet {note.sheet}: " if note.sheet else ""
        story.append(styles.para(f"{note.number}. {where}{note.text}", space_after=4))
    story += [
        Spacer(1, 4 * mm),
        styles.para(comments.reviewer.name, bold=True),
        styles.para(comments.reviewer.title),
    ]
    return render_pdf(
        story,
        title=f"Review comments {comments.submittal_number} Rev {comments.revision}",
        author=comments.organization.name,
        subject=f"Synthetic review memo for {comments.package_tag}",
        page_size=A4,
        fonts=TIMES,
        margins_mm=22,
    )


def render_review_comments(
    comments: ReviewComments, layout: CommentsLayout = CommentsLayout.A
) -> bytes:
    return _layout_a(comments) if layout is CommentsLayout.A else _layout_b(comments)
