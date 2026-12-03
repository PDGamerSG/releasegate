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
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Table, TableStyle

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
        table = Table(data, colWidths=list(widths), repeatRows=1 if header else 0)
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
) -> bytes:
    """Lay out ``story`` and return the PDF bytes. Same input, same bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        leftMargin=margins_mm * mm,
        rightMargin=margins_mm * mm,
        topMargin=margins_mm * mm,
        bottomMargin=(margins_mm + 6) * mm,
        title=title,
        author=author,
        subject=subject,
        creator="releasegate-synth",
        keywords="synthetic, ReleaseGate",
        invariant=1,
    )

    def on_page(canvas: Canvas, document: SimpleDocTemplate) -> None:
        canvas.saveState()
        width, _ = page_size
        canvas.setFont(fonts.italic, 7)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(margins_mm * mm, 10 * mm, SYNTHETIC_NOTICE)
        canvas.drawRightString(width - margins_mm * mm, 10 * mm, f"Page {document.page}")
        canvas.restoreState()
        if decorate is not None:
            decorate(canvas, document.page)

    doc.build(list(story), onFirstPage=on_page, onLaterPages=on_page)
    return buffer.getvalue()


def available_width(page_size: PageSize, margins_mm: float = 18) -> float:
    return page_size[0] - 2 * margins_mm * mm
