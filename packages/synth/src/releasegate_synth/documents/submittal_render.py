"""Render a :class:`Submittal` revision to PDF.

Layout A is a shop drawing set: landscape sheets inside a border with a title block in the
lower right corner naming the sheet, the submittal and its revision. Layout B is a product
data package: portrait data sheets under a coloured vendor header band.

A review stamp, when given, is drawn on top of the first page after its content, the way an
engineer stamps a returned submittal.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, PageBreak, Spacer, Table, TableStyle

from releasegate_synth.documents.pdf import (
    HELVETICA,
    Styles,
    available_width,
    render_pdf,
)
from releasegate_synth.documents.stamp import STAMP_HEIGHT, STAMP_WIDTH, ReviewStamp, stamp_at
from releasegate_synth.documents.submittal import Sheet, Submittal, SubmittalLayout

type PageDrawer = Callable[[Canvas, int], None]


@dataclass
class _SheetTracker:
    """Remembers which sheet is being laid out, so the title block can name it."""

    current: Sheet | None = None


class _SheetMarker(Flowable):
    """A zero-size flowable that records the start of a sheet."""

    def __init__(self, tracker: _SheetTracker, sheet: Sheet | None) -> None:
        super().__init__()
        self.tracker = tracker
        self.sheet = sheet
        self.width = 0
        self.height = 0

    def wrap(self, aW: float, aH: float) -> tuple[float, float]:  # noqa: N803
        return (0, 0)

    def draw(self) -> None:
        self.tracker.current = self.sheet


def _short_date(day: date) -> str:
    return f"{day.day:02d}-{day:%b}-{day.year}"


def _sections(submittal: Submittal) -> int | None:
    for attribute in submittal.attributes:
        if attribute.key == "number_of_sections":
            match = re.search(r"\d+", attribute.value)
            return int(match.group()) if match else None
    return None


def _elevation(sections: int, width: float) -> Drawing:
    """A schematic front elevation: one box per vertical section, numbered."""
    height = 45 * mm
    drawing = Drawing(width, height + 8 * mm)
    box = min(30 * mm, (width - 10 * mm) / max(sections, 1))
    for index in range(sections):
        x = 5 * mm + index * box
        frame = Rect(x, 6 * mm, box, height)
        frame.strokeColor = colors.black
        frame.fillColor = None
        drawing.add(frame)
        drawing.add(String(x + box / 2, 6 * mm + height / 2, str(index + 1), textAnchor="middle"))
    drawing.add(String(5 * mm, 1 * mm, "FRONT ELEVATION (NOT TO SCALE)", fontSize=7))
    return drawing


# --- Layout A: shop drawing set --------------------------------------------------------


def _title_block(submittal: Submittal, tracker: _SheetTracker) -> PageDrawer:
    page_width, _ = landscape(LETTER)

    def draw(canvas: Canvas, page: int) -> None:
        sheet = tracker.current
        canvas.setLineWidth(1.2)
        canvas.rect(8 * mm, 14 * mm, page_width - 16 * mm, landscape(LETTER)[1] - 22 * mm)
        x, y, w, h = page_width - 8 * mm - 125 * mm, 14 * mm, 125 * mm, 34 * mm
        canvas.setLineWidth(0.8)
        canvas.rect(x, y, w, h)
        rows = [
            (submittal.vendor.name, "Helvetica-Bold", 9),
            (f"Project: {submittal.project_name}", "Helvetica", 6.5),
            (f"Equipment: {submittal.package_tag} - {submittal.package_title}", "Helvetica", 7),
            (
                f"Sheet: {sheet.number if sheet else 'COVER'}    "
                f"Title: {sheet.title if sheet else 'Cover sheet'}",
                "Helvetica-Bold",
                7.5,
            ),
            (
                f"Submittal: {submittal.number}    Rev: {submittal.revision}    "
                f"Date: {submittal.issued.isoformat()}",
                "Helvetica-Bold",
                7.5,
            ),
            (f"Drawn by: {submittal.vendor_contact.name}", "Helvetica", 7),
        ]
        line_y = y + h - 6 * mm
        for value, font, size in rows:
            canvas.setFont(font, size)
            canvas.drawString(x + 2 * mm, line_y, value)
            line_y -= 5.2 * mm

    return draw


def _layout_a(submittal: Submittal, stamp: PageDrawer | None) -> bytes:
    page_size = landscape(LETTER)
    styles = Styles(HELVETICA, base_size=8.5, table_align="LEFT")
    width = available_width(page_size, margins_mm=14) - 130 * mm
    tracker = _SheetTracker()
    story: list[Flowable] = [
        _SheetMarker(tracker, None),
        styles.para("SHOP DRAWING SUBMITTAL", size=16, bold=True, space_after=6),
        styles.grid_table(
            [
                ["Submittal No.", submittal.number],
                ["Revision", submittal.revision],
                ["Date", submittal.issued.isoformat()],
                ["Project", f"{submittal.project_code} - {submittal.project_name}"],
                ["Equipment", f"{submittal.package_tag} - {submittal.package_title}"],
                ["Purchase order", submittal.po_number or "Not stated"],
                ["Specification section", submittal.spec_section or "Not stated"],
                ["Contractor", submittal.contractor.name],
                ["Prepared by", f"{submittal.vendor.name} ({submittal.vendor_contact.name})"],
            ],
            [width * 0.3, width * 0.7],
            header=False,
        ),
        Spacer(1, 4 * mm),
        styles.para("Sheet index", size=10, bold=True, space_after=2),
        styles.grid_table(
            [["Sheet", "Title"]] + [[s.number, s.title] for s in submittal.sheets],
            [width * 0.2, width * 0.8],
        ),
        Spacer(1, 4 * mm),
        styles.para("Deviations from the contract documents", size=10, bold=True, space_after=2),
    ]
    if submittal.deviations:
        story += [styles.para(f"{n}. {d}") for n, d in enumerate(submittal.deviations, 1)]
    else:
        story.append(styles.para("None. The equipment complies with the contract documents."))
    story += [
        Spacer(1, 4 * mm),
        styles.para("Revision history", size=10, bold=True, space_after=2),
        styles.grid_table(
            [["Rev", "Date", "Description"]]
            + [[e.revision, e.issued.isoformat(), e.description] for e in submittal.history],
            [width * 0.1, width * 0.2, width * 0.7],
        ),
    ]
    sections = _sections(submittal)
    for sheet in submittal.sheets:
        story += [
            PageBreak(),
            _SheetMarker(tracker, sheet),
            styles.para(
                f"{sheet.number}  {sheet.title.upper()}", size=13, bold=True, space_after=6
            ),
        ]
        if sheet.attributes:
            story.append(
                styles.grid_table(
                    [["Rating", "Value"]]
                    + [[submittal.label_for(a), a.value] for a in sheet.attributes],
                    [width * 0.4, width * 0.6],
                )
            )
        if sections and any(a.key == "number_of_sections" for a in sheet.attributes):
            story += [Spacer(1, 4 * mm), _elevation(sections, width)]
        if sheet.notes:
            story += [Spacer(1, 4 * mm), styles.para("NOTES", bold=True, space_after=2)]
            story += [styles.para(f"{n}. {note}") for n, note in enumerate(sheet.notes, 1)]

    title_block = _title_block(submittal, tracker)

    def decorate(canvas: Canvas, page: int) -> None:
        title_block(canvas, page)
        if stamp is not None and page == 1:
            stamp(canvas, page)

    return render_pdf(
        story,
        title=f"Submittal {submittal.number} Rev {submittal.revision}",
        author=submittal.vendor.name,
        subject=f"Synthetic shop drawing submittal for {submittal.package_tag}",
        page_size=page_size,
        fonts=HELVETICA,
        decorate=decorate,
        margins_mm=14,
        bottom_mm=52,
    )


# --- Layout B: product data package ----------------------------------------------------

BAND = colors.HexColor("#1F3A5F")


def _layout_b(submittal: Submittal, stamp: PageDrawer | None) -> bytes:
    styles = Styles(HELVETICA, base_size=9)
    width = available_width(LETTER, margins_mm=16)

    def band(canvas: Canvas, page: int) -> None:
        page_width, page_height = LETTER
        canvas.setFillColor(BAND)
        canvas.rect(0, page_height - 22 * mm, page_width, 22 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(16 * mm, page_height - 12 * mm, submittal.vendor.name)
        canvas.setFont("Helvetica", 9)
        canvas.drawString(16 * mm, page_height - 18 * mm, "TECHNICAL DATA SUBMITTAL")
        canvas.drawRightString(
            page_width - 16 * mm,
            page_height - 12 * mm,
            f"{submittal.number} / Revision {submittal.revision}",
        )
        if stamp is not None and page == 1:
            stamp(canvas, page)

    info_width = width - STAMP_WIDTH - 6 * mm
    info = styles.grid_table(
        [
            ["Submittal", submittal.number],
            ["Revision", submittal.revision],
            ["Date", _short_date(submittal.issued)],
            ["Reference PO", submittal.po_number or "-"],
            ["Project", submittal.project_name],
            ["Site", submittal.site],
            ["Equipment", f"{submittal.package_tag}: {submittal.package_title}"],
            ["Submitted to", submittal.contractor.name],
            ["Contact", submittal.vendor_contact.email],
        ],
        [info_width * 0.3, info_width * 0.7],
        header=False,
    )
    reserved = Table(
        [[styles.para("Reserved for reviewer's stamp", size=7, italic=True)]],
        colWidths=[STAMP_WIDTH],
        rowHeights=[STAMP_HEIGHT],
    )
    reserved.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.4, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
            ]
        )
    )
    top = Table([[info, reserved]], colWidths=[info_width + 6 * mm, STAMP_WIDTH])
    top.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story: list[Flowable] = [top, Spacer(1, 5 * mm)]
    for sheet in submittal.sheets:
        story.append(
            styles.para(
                f"Data sheet {sheet.number}: {sheet.title}", size=11, bold=True, space_after=3
            )
        )
        if sheet.attributes:
            table = styles.grid_table(
                [[submittal.label_for(a), a.value] for a in sheet.attributes],
                [width * 0.42, width * 0.58],
                header=False,
                grid=False,
            )
            table.setStyle(
                TableStyle(
                    [
                        (
                            "ROWBACKGROUNDS",
                            (0, 0),
                            (-1, -1),
                            [colors.white, colors.HexColor("#EEF2F7")],
                        ),
                        ("LINEBELOW", (0, -1), (-1, -1), 0.5, BAND),
                    ]
                )
            )
            story.append(table)
        story += [styles.para(f"Note: {note}", italic=True) for note in sheet.notes]
        story.append(Spacer(1, 5 * mm))

    story.append(styles.para("Statement of deviations", size=11, bold=True, space_after=3))
    if submittal.deviations:
        story += [styles.para(f"Deviation {n}: {d}") for n, d in enumerate(submittal.deviations, 1)]
    else:
        story.append(styles.para("No deviations from the specification are taken."))
    story += [
        Spacer(1, 5 * mm),
        styles.para("Revision log", size=11, bold=True, space_after=3),
        styles.grid_table(
            [["Revision", "Date", "Change"]]
            + [[e.revision, _short_date(e.issued), e.description] for e in submittal.history],
            [width * 0.15, width * 0.2, width * 0.65],
        ),
    ]
    return render_pdf(
        story,
        title=f"Technical data submittal {submittal.number} Revision {submittal.revision}",
        author=submittal.vendor.name,
        subject=f"Synthetic product data submittal for {submittal.package_tag}",
        page_size=LETTER,
        fonts=HELVETICA,
        decorate=band,
        margins_mm=16,
        top_mm=30,
    )


RENDERERS: dict[SubmittalLayout, Callable[[Submittal, PageDrawer | None], bytes]] = {
    SubmittalLayout.A: _layout_a,
    SubmittalLayout.B: _layout_b,
}


STAMP_POSITIONS: dict[SubmittalLayout, tuple[float, float]] = {
    SubmittalLayout.A: (
        landscape(LETTER)[0] - 14 * mm - STAMP_WIDTH,
        landscape(LETTER)[1] - 14 * mm - STAMP_HEIGHT,
    ),
    SubmittalLayout.B: (LETTER[0] - 16 * mm - STAMP_WIDTH, LETTER[1] - 30 * mm - STAMP_HEIGHT),
}
"""Where the reviewer puts the stamp on the first page: clear space, or the reserved box."""


def render_submittal(
    submittal: Submittal,
    layout: SubmittalLayout = SubmittalLayout.A,
    stamp: ReviewStamp | None = None,
) -> bytes:
    """Render one submittal revision, optionally stamped on its first page.

    The stamp may name a different revision than the submittal. That is deliberate: a
    stamp is valid only for the revision it names.
    """
    drawer = None if stamp is None else stamp_at(stamp, *STAMP_POSITIONS[layout])
    return RENDERERS[layout](submittal, drawer)
