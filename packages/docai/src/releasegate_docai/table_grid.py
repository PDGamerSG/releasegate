"""Grids of cells, each a box on the page and the words printed in it.

Both table engines produce a :data:`Grid`; :func:`releasegate_docai.tables.build_table`
turns it into a :class:`~releasegate_docai.tables.Table`. This module also holds the ruled
engine's half that works on the page model: it fills a drawn grid with the page's words.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from releasegate_core.evidence import BBox
from releasegate_docai import pdf
from releasegate_docai.pages import Word


@dataclass(frozen=True)
class Slot:
    """One grid cell: its area and the words whose centre lies in it, in reading order."""

    bbox: BBox
    words: list[Word]


Grid = list[list[Slot | None]]
"""Rows of slots. ``None`` marks a grid position covered by a merged cell."""


def centre(word: Word) -> tuple[float, float]:
    x0, y0, x1, y1 = word.bbox
    return ((x0 + x1) / 2, (y0 + y1) / 2)


def inside(point: tuple[float, float], box: BBox) -> bool:
    x, y = point
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def ruled_grid(words: Sequence[Word], table: pdf.RawTable) -> Grid:
    """A drawn grid filled with the words whose centre falls in each cell.

    A word on a shared border goes to the first cell that holds it, so no word is counted
    twice.
    """
    taken: set[int] = set()
    grid: Grid = []
    for raw_row in table.rows:
        row: list[Slot | None] = []
        for rect in raw_row:
            if rect is None:
                row.append(None)
                continue
            mine = [
                (i, w) for i, w in enumerate(words) if i not in taken and inside(centre(w), rect)
            ]
            taken.update(i for i, _ in mine)
            row.append(Slot(bbox=rect, words=[w for _, w in mine]))
        grid.append(row)
    return grid
