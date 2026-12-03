"""Vector review stamps for returned submittals.

A stamp names the reviewing firm, the disposition, the reviewer and their role, the review
date, and the submittal number and revision it applies to. A stamp is valid only for the
revision it names, so scenarios can put a stamp for revision B on a revision C sheet
(SPEC §18 case 4).

Two styles exist. A checkbox stamp prints all five dispositions with one ticked. A single
stamp prints only the chosen disposition, in large letters. Every wording a stamp can print
parses back to its disposition with :meth:`Disposition.parse`; a test checks that.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit  # pyright: ignore[reportUnknownVariableType]
from reportlab.pdfgen.canvas import Canvas

from releasegate_core.enums import Disposition
from releasegate_synth import handwriting
from releasegate_synth.handwriting import Messiness
from releasegate_synth.registry import SyntheticOrganization, SyntheticPerson


class StampStyle(StrEnum):
    CHECKBOX = "checkbox"
    SINGLE = "single"


LEGEND: dict[Disposition, str] = {
    Disposition.APPROVED: "NO EXCEPTIONS TAKEN",
    Disposition.APPROVED_AS_NOTED: "MAKE CORRECTIONS NOTED",
    Disposition.REVISE_AND_RESUBMIT: "REVISE AND RESUBMIT",
    Disposition.REJECTED: "REJECTED",
    Disposition.FOR_RECORD_ONLY: "FOR RECORD ONLY",
}
"""Default wording for each disposition, in the order a checkbox stamp lists them."""

WORDINGS: dict[Disposition, tuple[str, ...]] = {
    Disposition.APPROVED: ("NO EXCEPTIONS TAKEN", "APPROVED", "REVIEWED - NO EXCEPTIONS TAKEN"),
    Disposition.APPROVED_AS_NOTED: (
        "MAKE CORRECTIONS NOTED",
        "APPROVED AS NOTED",
        "EXCEPTIONS NOTED",
        "FURNISH AS CORRECTED",
    ),
    Disposition.REVISE_AND_RESUBMIT: ("REVISE AND RESUBMIT", "AMEND AND RESUBMIT"),
    Disposition.REJECTED: ("REJECTED", "NOT APPROVED"),
    Disposition.FOR_RECORD_ONLY: (
        "FOR RECORD ONLY",
        "REVIEWED FOR GENERAL CONFORMANCE",
        "RECEIPT ACKNOWLEDGED",
        "FOR INFORMATION ONLY",
    ),
}
"""Wordings seen on real stamps for each disposition."""

DEFAULT_DISCLAIMER = (
    "Review is only for general conformance with the design concept and the contract "
    "documents. The contractor remains responsible for dimensions, quantities, fabrication "
    "and coordination."
)

INK: dict[str, colors.Color] = {
    "red": colors.Color(0.72, 0.08, 0.08),
    "blue": colors.Color(0.08, 0.2, 0.62),
    "green": colors.Color(0.08, 0.45, 0.2),
    "black": colors.black,
}

STAMP_WIDTH = 92 * mm
STAMP_HEIGHT = 64 * mm


class ReviewStamp(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    synthetic: Literal[True] = True
    organization: SyntheticOrganization
    reviewer: SyntheticPerson
    role_title: str | None = None
    """Printed role. Defaults to the reviewer's title."""
    reviewed_on: date
    disposition: Disposition
    wording: str | None = None
    """Printed disposition wording. Defaults to the legend wording."""
    submittal_number: Annotated[str, Field(min_length=1)]
    revision: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,3}$")]
    """The revision this stamp applies to. It may differ from the sheet's revision."""
    style: StampStyle = StampStyle.CHECKBOX
    ink: Literal["red", "blue", "green", "black"] = "red"
    rotation: Annotated[float, Field(ge=-10, le=10)] = 0
    comments_attached: bool = False
    disclaimer: str = DEFAULT_DISCLAIMER
    handwriting: Messiness | None = None
    """When set, the reviewer's initials, the date and the revision are written by hand,
    and a checkbox stamp is ticked by hand. Handwriting has no text layer."""
    handwriting_seed: int = 0

    @model_validator(mode="after")
    def _wording_matches(self) -> Self:
        if Disposition.parse(self.printed_wording) is not self.disposition:
            raise ValueError(
                f"wording {self.printed_wording!r} does not read as {self.disposition.value}"
            )
        return self

    @property
    def printed_wording(self) -> str:
        return self.wording or LEGEND[self.disposition]

    @property
    def printed_role(self) -> str:
        return self.role_title or self.reviewer.title

    @property
    def handwritten_date(self) -> str:
        day = self.reviewed_on
        return f"{day.month}/{day.day}/{day.year % 100:02d}"


def _date_text(stamp: ReviewStamp) -> str:
    day = stamp.reviewed_on
    if stamp.style is StampStyle.CHECKBOX:
        return day.isoformat()
    return f"{day.day:02d} {day:%b}".upper() + f" {day.year}"


def draw_stamp(canvas: Canvas, stamp: ReviewStamp, x: float, y: float) -> None:
    """Draw ``stamp`` with its lower-left corner at ``(x, y)``."""
    ink = INK[stamp.ink]
    canvas.saveState()
    canvas.translate(x + STAMP_WIDTH / 2, y + STAMP_HEIGHT / 2)
    canvas.rotate(stamp.rotation)
    canvas.translate(-STAMP_WIDTH / 2, -STAMP_HEIGHT / 2)
    canvas.setStrokeColor(ink)
    canvas.setFillColor(ink)
    canvas.setLineWidth(1.6)
    canvas.roundRect(0, 0, STAMP_WIDTH, STAMP_HEIGHT, 3 * mm, stroke=1, fill=0)
    canvas.setLineWidth(0.6)
    canvas.roundRect(1.5 * mm, 1.5 * mm, STAMP_WIDTH - 3 * mm, STAMP_HEIGHT - 3 * mm, 2 * mm)

    top = STAMP_HEIGHT - 6 * mm
    canvas.setFont("Helvetica-Bold", 8.5)
    canvas.drawCentredString(STAMP_WIDTH / 2, top, stamp.organization.name.upper())
    canvas.setFont("Helvetica", 6.5)
    canvas.drawCentredString(STAMP_WIDTH / 2, top - 3.6 * mm, "SHOP DRAWING REVIEW")
    cursor = top - 8 * mm

    hand = random.Random(stamp.handwriting_seed)
    if stamp.style is StampStyle.CHECKBOX:
        canvas.setFont("Helvetica-Bold", 7.5)
        for disposition, legend in LEGEND.items():
            chosen = disposition is stamp.disposition
            wording = stamp.printed_wording if chosen else legend
            if stamp.handwriting is None:
                canvas.drawString(5 * mm, cursor, f"{'[X]' if chosen else '[ ]'} {wording}")
            else:
                canvas.drawString(5 * mm, cursor, f"[ ] {wording}")
                if chosen:
                    handwriting.tick(
                        canvas, 4.6 * mm, cursor - 0.6 * mm, 3.6 * mm, hand, stamp.handwriting
                    )
            cursor -= 3.6 * mm
    else:
        canvas.setLineWidth(1.2)
        canvas.rect(5 * mm, cursor - 6 * mm, STAMP_WIDTH - 10 * mm, 9 * mm)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawCentredString(STAMP_WIDTH / 2, cursor - 3.2 * mm, stamp.printed_wording)
        cursor -= 11 * mm

    canvas.setFont("Helvetica", 7)
    if stamp.handwriting is None:
        fields = [
            f"Reviewed by: {stamp.reviewer.name}",
            f"Role: {stamp.printed_role}",
            f"Date: {_date_text(stamp)}",
            f"Submittal No. {stamp.submittal_number}  Rev {stamp.revision}",
        ]
        if stamp.comments_attached:
            fields.append("SEE ATTACHED REVIEW COMMENTS")
        for line in fields:
            canvas.drawString(5 * mm, cursor, line)
            cursor -= 3.4 * mm
    else:
        cursor = _handwritten_fields(canvas, stamp, cursor, hand, stamp.handwriting)

    canvas.setFont("Helvetica", 4.6)
    for line in _wrap(stamp.disclaimer, "Helvetica", 4.6, STAMP_WIDTH - 10 * mm):
        if cursor < 3 * mm:
            break
        canvas.drawString(5 * mm, cursor, line)
        cursor -= 2.2 * mm
    canvas.restoreState()


def _handwritten_fields(
    canvas: Canvas, stamp: ReviewStamp, cursor: float, hand: random.Random, style: Messiness
) -> float:
    """Typed field labels with handwritten initials, date and revision."""
    size = 3.2 * mm
    line_height = 4.4 * mm
    rows: list[tuple[str, str | None]] = [
        ("By:", handwriting.initials(stamp.reviewer.name)),
        (f"Role: {stamp.printed_role}", None),
        ("Date:", stamp.handwritten_date),
        (f"Submittal No. {stamp.submittal_number}  Rev", stamp.revision),
    ]
    for label, written in rows:
        canvas.drawString(5 * mm, cursor, label)
        if written is not None:
            start = 5 * mm + canvas.stringWidth(label, "Helvetica", 7) + 2 * mm
            handwriting.write(canvas, written, start, cursor - 0.5 * mm, size, hand, style)
        cursor -= line_height
    if stamp.comments_attached:
        canvas.drawString(5 * mm, cursor, "SEE ATTACHED REVIEW COMMENTS")
        cursor -= 3.4 * mm
    return cursor


def _wrap(text: str, font: str, size: float, width: float) -> list[str]:
    raw = cast(list[object], simpleSplit(text, font, size, width))
    return [str(line) for line in raw]


def stamp_at(stamp: ReviewStamp, x: float, y: float) -> Callable[[Canvas, int], None]:
    """A page decorator that draws ``stamp`` on the first page."""

    def decorate(canvas: Canvas, page: int) -> None:
        if page == 1:
            draw_stamp(canvas, stamp, x, y)

    return decorate
