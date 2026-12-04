# pymupdf ships no type information for its drawing calls.
# pyright: reportUnknownMemberType=false, reportUnknownArgumentType=false
# pyright: reportUnknownVariableType=false
from __future__ import annotations

from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "synthetic"


def document(path: str) -> bytes:
    """A committed synthetic document, by path relative to ``data/synthetic``."""
    return (DATA / path).read_bytes()


def text_pdf(lines: list[str], *, watermark: str | None = None) -> bytes:
    """A one-page PDF with ``lines`` of 10 pt text and, optionally, a large word drawn at
    an angle across them like a status watermark."""
    document = pymupdf.open()
    page = document.new_page()
    for number, line in enumerate(lines):
        page.insert_text((72, 100 + 14 * number), line, fontsize=10)
    if watermark is not None:
        pivot = pymupdf.Point(150, 100 + 7 * len(lines))
        page.insert_text(
            pivot, watermark, fontsize=72, morph=(pivot, pymupdf.Matrix(1, 1).prerotate(-40))
        )
    data: bytes = document.tobytes()
    return data


def pairs_pdf(rows: list[tuple[str, str]]) -> bytes:
    """A one-page PDF with label and value columns and no rules, like a form's data block."""
    document = pymupdf.open()
    page = document.new_page()
    for number, (label, value) in enumerate(rows):
        page.insert_text((72, 100 + 16 * number), label, fontsize=10)
        page.insert_text((260, 100 + 16 * number), value, fontsize=10)
    data: bytes = document.tobytes()
    return data
