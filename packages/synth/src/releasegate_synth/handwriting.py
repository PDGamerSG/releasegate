"""Handwriting-style strokes for initials, dates and tick marks on review stamps.

Reviewers often fill in a stamp by hand: initials, the date, the revision, and a tick in
one box. Handwritten marks have no text layer, so a reader must look at them. Glyphs here
are simple polylines on a 4 by 6 grid, drawn with a slant and seeded jitter so that each
stamp looks a little different. Messier writing is harder to read, which is the point.
"""

# reportlab path methods are only partly typed.
# pyright: reportUnknownMemberType=false

from __future__ import annotations

import random
from typing import Literal

from reportlab.lib import colors
from reportlab.pdfgen.canvas import Canvas

type Stroke = tuple[tuple[float, float], ...]

Messiness = Literal["neat", "messy", "scribbled"]

JITTER: dict[Messiness, float] = {"neat": 0.12, "messy": 0.38, "scribbled": 0.85}
"""Standard deviation of point jitter, in grid units."""

_O: Stroke = ((1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0))
_P: Stroke = ((0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3))

GLYPHS: dict[str, tuple[Stroke, ...]] = {
    "0": (_O,),
    "1": (((1, 5), (2, 6), (2, 0)),),
    "2": (((0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (0, 0), (4, 0)),),
    "3": (((0, 6), (4, 6), (2, 3.5), (3.5, 3), (4, 1.5), (3, 0), (1, 0), (0, 1)),),
    "4": (((3, 0), (3, 6), (0, 2), (4, 2)),),
    "5": (((4, 6), (0, 6), (0, 3.5), (3, 3.5), (4, 2.5), (4, 1), (3, 0), (0, 0)),),
    "6": (((4, 6), (1, 6), (0, 4), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2.5), (3, 3.5), (0, 3)),),
    "7": (((0, 6), (4, 6), (1.5, 0)),),
    "8": (
        (
            (2, 3),
            (0.5, 4),
            (0.5, 5.3),
            (2, 6),
            (3.5, 5.3),
            (3.5, 4),
            (2, 3),
            (0, 1.8),
            (0.5, 0.4),
            (2, 0),
            (3.5, 0.4),
            (4, 1.8),
            (2, 3),
        ),
    ),
    "9": (((4, 3), (1, 3), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 0)),),
    "/": (((0, 0), (4, 6)),),
    "-": (((0.5, 3), (3.5, 3)),),
    ".": (((2, 0), (2, 0.4)),),
    "A": (((0, 0), (2, 6), (4, 0)), ((1, 2.5), (3, 2.5))),
    "B": (
        ((0, 0), (0, 6), (3, 6), (4, 5), (3, 3.2), (0, 3.2)),
        ((3, 3.2), (4, 2), (4, 1), (3, 0), (0, 0)),
    ),
    "C": (((4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1)),),
    "D": (((0, 0), (0, 6), (2.5, 6), (4, 4.5), (4, 1.5), (2.5, 0), (0, 0)),),
    "E": (((4, 6), (0, 6), (0, 0), (4, 0)), ((0, 3), (3, 3))),
    "F": (((4, 6), (0, 6), (0, 0)), ((0, 3), (3, 3))),
    "G": (((4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1), (4, 3), (2, 3)),),
    "H": (((0, 0), (0, 6)), ((4, 0), (4, 6)), ((0, 3), (4, 3))),
    "I": (((2, 0), (2, 6)), ((1, 6), (3, 6)), ((1, 0), (3, 0))),
    "J": (((4, 6), (4, 1), (3, 0), (1, 0), (0, 1)),),
    "K": (((0, 0), (0, 6)), ((4, 6), (0, 2.5)), ((1.2, 3.5), (4, 0))),
    "L": (((0, 6), (0, 0), (4, 0)),),
    "M": (((0, 0), (0, 6), (2, 3), (4, 6), (4, 0)),),
    "N": (((0, 0), (0, 6), (4, 0), (4, 6)),),
    "O": (_O,),
    "P": (_P,),
    "Q": (_O, ((2.5, 1.5), (4, 0))),
    "R": (_P, ((2, 3), (4, 0))),
    "S": (((4, 5), (3, 6), (1, 6), (0, 5), (0, 4), (4, 2), (4, 1), (3, 0), (1, 0), (0, 1)),),
    "T": (((0, 6), (4, 6)), ((2, 6), (2, 0))),
    "U": (((0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)),),
    "V": (((0, 6), (2, 0), (4, 6)),),
    "W": (((0, 6), (1, 0), (2, 4), (3, 0), (4, 6)),),
    "X": (((0, 0), (4, 6)), ((0, 6), (4, 0))),
    "Y": (((0, 6), (2, 3), (4, 6)), ((2, 3), (2, 0))),
    "Z": (((0, 6), (4, 6), (0, 0), (4, 0)),),
    " ": (),
}

TICK: tuple[Stroke, ...] = (((0, 3), (1.5, 0.5), (5, 6)),)

INK = colors.Color(0.12, 0.16, 0.42)


def initials(name: str) -> str:
    return "".join(part[0] for part in name.split() if part).upper()


def supported(text: str) -> bool:
    return all(ch in GLYPHS for ch in text.upper())


def _draw_strokes(
    canvas: Canvas,
    strokes: tuple[Stroke, ...],
    x: float,
    y: float,
    unit: float,
    jitter: float,
    rng: random.Random,
) -> None:
    for stroke in strokes:
        if len(stroke) < 2:
            continue
        path = canvas.beginPath()
        for index, (gx, gy) in enumerate(stroke):
            px = x + (gx + gy * 0.22 + rng.gauss(0, jitter)) * unit
            py = y + (gy + rng.gauss(0, jitter)) * unit
            if index == 0:
                path.moveTo(px, py)
            else:
                path.lineTo(px, py)
        canvas.drawPath(path, stroke=1, fill=0)


def write(
    canvas: Canvas,
    text: str,
    x: float,
    y: float,
    height: float,
    rng: random.Random,
    messiness: Messiness = "neat",
) -> float:
    """Draw ``text`` in handwriting with its baseline at ``(x, y)``. Returns the width used.

    The strokes are vector paths, not text, so nothing is added to the text layer.
    """
    unknown = sorted({ch for ch in text.upper() if ch not in GLYPHS})
    if unknown:
        raise ValueError(f"no handwriting glyph for {unknown}")
    unit = height / 6
    jitter = JITTER[messiness]
    canvas.saveState()
    canvas.setStrokeColor(INK)
    canvas.setLineWidth(max(0.6, unit * 0.32))
    canvas.setLineCap(1)
    canvas.setLineJoin(1)
    cursor = x
    for ch in text.upper():
        baseline = y + rng.gauss(0, jitter * 0.5) * unit
        _draw_strokes(canvas, GLYPHS[ch], cursor, baseline, unit, jitter, rng)
        cursor += (5.4 + rng.gauss(0, jitter)) * unit
    canvas.restoreState()
    return cursor - x


def tick(
    canvas: Canvas, x: float, y: float, height: float, rng: random.Random, messiness: Messiness
) -> None:
    """A hand-drawn tick with its lower-left corner near ``(x, y)``."""
    unit = height / 6
    canvas.saveState()
    canvas.setStrokeColor(INK)
    canvas.setLineWidth(max(0.8, unit * 0.45))
    canvas.setLineCap(1)
    _draw_strokes(canvas, TICK, x, y, unit, JITTER[messiness], rng)
    canvas.restoreState()
