"""Shared PDF plumbing for synthetic documents.

Documents are drawn with reportlab's platypus layer, so every word is real text that a PDF
reader can extract. Rendering is deterministic: reportlab's invariant mode fixes the
creation date and document id, so the same input gives byte-identical PDFs and the same
sha256 on every run.

Every page carries a footer saying the document is synthetic.
"""

from __future__ import annotations

import io
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    PageTemplate,
    Paragraph,
    Table,
    TableStyle,
)

SYNTHETIC_NOTICE = (
    "SYNTHETIC DOCUMENT generated for ReleaseGate evaluation. All names are fictional."
)

PageSize = tuple[float, float]
Alignment = Literal[0, 1, 2, 4]
"""Left, centre, right, justify."""

HEADER_SHADE = colors.HexColor("#E6E6E6")


@dataclass(frozen=True)
class Fonts:
    regular: str
    bold: str
    italic: str


HELVETICA = Fonts("Helvetica", "Helvetica-Bold", "Helvetica-Oblique")
TIMES = Fonts("Times-Roman", "Times-Bold", "Times-Italic")
COURIER = Fonts("Courier", "Courier-Bold", "Courier-Oblique")

PAGE_SIZES: dict[str, PageSize] = {"letter": LETTER, "a4": A4}


def text(value: str) -> str:
    """Escape plain text for a reportlab Paragraph. Newlines become line breaks."""
    return "<br/>".join(escape(part) for part in value.split("\n"))


@dataclass(frozen=True)
class Styles:
    fonts: Fonts
    base_size: float = 9.0
    table_align: Literal["LEFT", "CENTER", "RIGHT"] = "CENTER"

    def style(
        self,
        name: str,
        *,
        size: float | None = None,
        bold: bool = False,
        italic: bool = False,
        align: Alignment = 0,
        space_after: float = 0,
        color: colors.Color = colors.black,
    ) -> ParagraphStyle:
        font = self.fonts.bold if bold else self.fonts.italic if italic else self.fonts.regular
        font_size = size or self.base_size
        return ParagraphStyle(
            name,
            fontName=font,
            fontSize=font_size,
            leading=font_size * 1.25,
            alignment=align,
            spaceAfter=space_after,
            textColor=color,
        )

    def para(
        self,
        value: str,
        *,
        size: float | None = None,
        bold: bool = False,
        italic: bool = False,
        align: Alignment = 0,
        space_after: float = 0,
        color: colors.Color = colors.black,
    ) -> Paragraph:
        style = self.style(
            "p",
            size=size,
            bold=bold,
            italic=italic,
            align=align,
            space_after=space_after,
            color=color,
        )
        return Paragraph(text(value), style)

    def grid_table(
        self,
        rows: Sequence[Sequence[str]],
        widths: Sequence[float],
        *,
        header: bool = True,
        shade: colors.Color = HEADER_SHADE,
        grid: bool = True,
    ) -> Table:
        """A table whose cells wrap, so long values stay on the page as real text."""
        cell = self.style("cell")
        head = self.style("head", bold=True)
        data = [
            [Paragraph(text(v), head if header and r == 0 else cell) for v in row]
            for r, row in enumerate(rows)
        ]
        table = Table(
            data, colWidths=list(widths), repeatRows=1 if header else 0, hAlign=self.table_align
        )
        commands: list[Any] = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ]
        if grid:
            commands.append(("GRID", (0, 0), (-1, -1), 0.5, colors.black))
        if header:
            commands.append(("BACKGROUND", (0, 0), (-1, 0), shade))
        table.setStyle(TableStyle(commands))
        return table


type PageDecorator = Callable[[Canvas, int], None]
"""Draws on top of a finished page, given the canvas and the 1-based page number."""


def render_pdf(
    story: Sequence[Flowable],
    *,
    title: str,
    author: str,
    subject: str,
    page_size: PageSize = LETTER,
    fonts: Fonts = HELVETICA,
    decorate: PageDecorator | None = None,
    margins_mm: float = 18,
    bottom_mm: float | None = None,
    top_mm: float | None = None,
) -> bytes:
    """Lay out ``story`` and return the PDF bytes. Same input, same bytes.

    ``decorate`` runs after each page's content, so stamps and watermarks sit on top.
    ``bottom_mm`` and ``top_mm`` reserve space for a title block or a header band.
    """
    buffer = io.BytesIO()
    bottom = (bottom_mm if bottom_mm is not None else margins_mm + 6) * mm
    top = (top_mm if top_mm is not None else margins_mm) * mm
    doc = BaseDocTemplate(
        buffer,
        pagesize=page_size,
        leftMargin=margins_mm * mm,
        rightMargin=margins_mm * mm,
        topMargin=top,
        bottomMargin=bottom,
        title=title,
        author=author,
        subject=subject,
        creator="releasegate-synth",
        keywords="synthetic, ReleaseGate",
        invariant=1,
    )
    width, height = page_size
    frame = Frame(
        margins_mm * mm,
        bottom,
        width - 2 * margins_mm * mm,
        height - top - bottom,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )

    def footer(canvas: Canvas, document: BaseDocTemplate) -> None:
        canvas.saveState()
        canvas.setFont(fonts.italic, 7)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(margins_mm * mm, 8 * mm, SYNTHETIC_NOTICE)
        canvas.drawRightString(width - margins_mm * mm, 8 * mm, f"Page {document.page}")
        canvas.restoreState()

    def on_page_end(canvas: Canvas, document: BaseDocTemplate) -> None:
        if decorate is not None:
            canvas.saveState()
            decorate(canvas, document.page)
            canvas.restoreState()

    doc.addPageTemplates(
        [PageTemplate(id="page", frames=[frame], onPage=footer, onPageEnd=on_page_end)]
    )
    doc.build(list(story))
    return buffer.getvalue()


def available_width(page_size: PageSize, margins_mm: float = 18) -> float:
    return page_size[0] - 2 * margins_mm * mm
