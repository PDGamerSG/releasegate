"""Synthetic transmittal cover sheets.

A transmittal records what was sent, by whom, to whom, when and why. Submittals travel to
the engineer "for review" and come back "reviewed" with an action per item. The dates on a
transmittal are evidence in their own right: they can disagree with an email about the
same exchange (SPEC §18 case 9).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Spacer

from releasegate_synth.documents.pdf import (
    HELVETICA,
    TIMES,
    Styles,
    available_width,
    render_pdf,
)
from releasegate_synth.registry import SyntheticOrganization, SyntheticPerson


class TransmittalPurpose(StrEnum):
    FOR_REVIEW = "for_review"
    FOR_APPROVAL = "for_approval"
    REVIEWED = "reviewed"
    """Returned by the reviewer with an action on each item."""
    FOR_RECORD = "for_record"
    FOR_INFORMATION = "for_information"


PURPOSE_WORDS: dict[TransmittalPurpose, str] = {
    TransmittalPurpose.FOR_REVIEW: "For review and comment",
    TransmittalPurpose.FOR_APPROVAL: "For approval",
    TransmittalPurpose.REVIEWED: "Reviewed - returned with action shown",
    TransmittalPurpose.FOR_RECORD: "For record",
    TransmittalPurpose.FOR_INFORMATION: "For information",
}


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TransmittalItem(_Model):
    reference: Annotated[str, Field(min_length=1)]
    """Submittal or document number."""
    revision: Annotated[str, Field(min_length=1)]
    description: Annotated[str, Field(min_length=1)]
    copies: Annotated[int, Field(ge=1)] = 1
    action: str | None = None
    """The reviewer's action on a returned item, in the reviewer's words."""


class TransmittalLayout(StrEnum):
    A = "a"
    """Form with tick boxes for the purpose and a ruled item table."""
    B = "b"
    """Memo style on A4 with a numbered item list."""


class Transmittal(_Model):
    synthetic: Literal[True] = True
    number: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$")]
    sent: date
    project_code: str
    project_name: str
    sender_org: SyntheticOrganization
    sender: SyntheticPerson
    recipient_org: SyntheticOrganization
    recipient: SyntheticPerson
    purpose: TransmittalPurpose
    items: Annotated[list[TransmittalItem], Field(min_length=1)]
    remarks: tuple[str, ...] = ()
    copies_to: tuple[SyntheticPerson, ...] = ()
    response_due: date | None = None


def _checkbox(selected: bool) -> str:
    return "[X]" if selected else "[ ]"


def _layout_a(transmittal: Transmittal) -> bytes:
    styles = Styles(HELVETICA, base_size=9)
    width = available_width(LETTER)
    story: list[Flowable] = [
        styles.para(transmittal.sender_org.name, size=13, bold=True),
        styles.para("LETTER OF TRANSMITTAL", size=15, bold=True, align=TA_RIGHT, space_after=6),
        styles.grid_table(
            [
                ["Transmittal No.", transmittal.number, "Date sent", transmittal.sent.isoformat()],
                ["Project", transmittal.project_name, "Project code", transmittal.project_code],
                [
                    "To",
                    f"{transmittal.recipient.name}, {transmittal.recipient.title}\n"
                    f"{transmittal.recipient_org.name}",
                    "From",
                    f"{transmittal.sender.name}, {transmittal.sender.title}\n"
                    f"{transmittal.sender_org.name}",
                ],
                [
                    "Response due",
                    transmittal.response_due.isoformat() if transmittal.response_due else "-",
                    "Copies to",
                    ", ".join(p.name for p in transmittal.copies_to) or "-",
                ],
            ],
            [width * 0.15, width * 0.38, width * 0.15, width * 0.32],
            header=False,
        ),
        Spacer(1, 4 * mm),
        styles.para("These are transmitted:", bold=True, space_after=2),
    ]
    story += [
        styles.para(f"{_checkbox(purpose is transmittal.purpose)} {words}")
        for purpose, words in PURPOSE_WORDS.items()
    ]
    rows = [["Item", "Reference", "Rev", "Description", "Copies", "Action"]] + [
        [
            str(n),
            item.reference,
            item.revision,
            item.description,
            str(item.copies),
            item.action or "",
        ]
        for n, item in enumerate(transmittal.items, start=1)
    ]
    story += [
        Spacer(1, 4 * mm),
        styles.grid_table(
            rows,
            [
                width * 0.06,
                width * 0.17,
                width * 0.06,
                width * 0.37,
                width * 0.08,
                width * 0.26,
            ],
        ),
        Spacer(1, 4 * mm),
    ]
    if transmittal.remarks:
        story.append(styles.para("Remarks", bold=True, space_after=2))
        story += [styles.para(remark) for remark in transmittal.remarks]
        story.append(Spacer(1, 4 * mm))
    story.append(styles.para(f"Signed: {transmittal.sender.name}", bold=True))
    return render_pdf(
        story,
        title=f"Transmittal {transmittal.number}",
        author=transmittal.sender_org.name,
        subject="Synthetic letter of transmittal",
        page_size=LETTER,
        fonts=HELVETICA,
    )


def _long(day: date) -> str:
    return f"{day.day} {day:%B} {day.year}"


def _layout_b(transmittal: Transmittal) -> bytes:
    styles = Styles(TIMES, base_size=10.5)
    story: list[Flowable] = [
        styles.para(f"{transmittal.sender_org.name} - Document Transmittal", size=13, bold=True),
        Spacer(1, 3 * mm),
        styles.para(f"Ref: {transmittal.number}"),
        styles.para(f"Date: {_long(transmittal.sent)}"),
        styles.para(f"To: {transmittal.recipient.name} ({transmittal.recipient_org.name})"),
        styles.para(f"From: {transmittal.sender.name} ({transmittal.sender.title})"),
        styles.para(f"Project: {transmittal.project_name}"),
        styles.para(f"Purpose: {PURPOSE_WORDS[transmittal.purpose]}", bold=True, space_after=6),
        styles.para("We enclose the following:", space_after=3),
    ]
    for n, item in enumerate(transmittal.items, start=1):
        line = f"{n}. {item.reference} revision {item.revision}: {item.description}"
        if item.copies > 1:
            line += f" ({item.copies} copies)"
        story.append(styles.para(line))
        if item.action:
            story.append(styles.para(f"Action taken: {item.action}", bold=True))
    if transmittal.response_due:
        story += [
            Spacer(1, 3 * mm),
            styles.para(f"Please respond by {_long(transmittal.response_due)}."),
        ]
    if transmittal.remarks:
        story.append(Spacer(1, 3 * mm))
        story += [styles.para(remark) for remark in transmittal.remarks]
    story += [
        Spacer(1, 8 * mm),
        styles.para("Regards,"),
        styles.para(transmittal.sender.name, bold=True),
        styles.para(transmittal.sender.title),
    ]
    if transmittal.copies_to:
        story += [
            Spacer(1, 4 * mm),
            styles.para("cc: " + "; ".join(p.name for p in transmittal.copies_to), size=9),
        ]
    return render_pdf(
        story,
        title=f"Document transmittal {transmittal.number}",
        author=transmittal.sender_org.name,
        subject="Synthetic document transmittal",
        page_size=A4,
        fonts=TIMES,
        margins_mm=22,
    )


RENDERERS: dict[TransmittalLayout, Callable[[Transmittal], bytes]] = {
    TransmittalLayout.A: _layout_a,
    TransmittalLayout.B: _layout_b,
}


def render_transmittal(
    transmittal: Transmittal, layout: TransmittalLayout = TransmittalLayout.A
) -> bytes:
    return RENDERERS[layout](transmittal)
