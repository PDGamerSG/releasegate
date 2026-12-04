"""Page geometry shared by the span matcher: visual rows and alternative reading orders.

Boxes are ``(x0, y0, x1, y1)`` in PDF points with the origin at the top-left, the
:data:`releasegate_core.evidence.BBox` convention.
"""

from __future__ import annotations

from collections.abc import Sequence

from releasegate_core.evidence import BBox
from releasegate_docai.pages import Page

ROW_OVERLAP = 0.5
"""Two boxes sit on the same visual row when their vertical extents overlap by at least
this share of the shorter box's height (the rule :mod:`releasegate_docai.pages` uses)."""


def height(box: BBox) -> float:
    return box[3] - box[1]


def vertical_overlap(a: BBox, b: BBox) -> float:
    return min(a[3], b[3]) - max(a[1], b[1])


def same_row(a: BBox, b: BBox) -> bool:
    shorter = min(height(a), height(b))
    return shorter > 0 and vertical_overlap(a, b) >= ROW_OVERLAP * shorter


def rows(page: Page, members: Sequence[int]) -> list[list[int]]:
    """Word indices grouped into visual rows, top to bottom, each row left to right.

    A word joins a row when it shares the row with the row's first word. Comparing with
    the first word, not the row's growing extent, keeps two stacked rows from chaining
    into one, which is what happens to a stamp's "Date:" and "Submittal No." lines in the
    reader's own line grouping.
    """

    def middle(index: int) -> float:
        box = page.words[index].bbox
        return (box[1] + box[3]) / 2

    grouped: list[list[int]] = []
    for index in sorted(members, key=lambda i: (middle(i), page.words[i].bbox[0])):
        if grouped and same_row(page.words[grouped[-1][0]].bbox, page.words[index].bbox):
            grouped[-1].append(index)
        else:
            grouped.append([index])
    return [sorted(row, key=lambda i: page.words[i].bbox[0]) for row in grouped]


def block_rows(page: Page) -> list[list[int]]:
    """Read each block in native line order, using geometry when line ids are absent.

    A rotated stamp can have several word baselines on the same visual row. The
    native line ids keep each checkbox and its wording together in that case.
    """
    blocks: dict[int, list[int]] = {}
    for index, word in enumerate(page.words):
        blocks.setdefault(word.block, []).append(index)
    result: list[list[int]] = []
    for members in blocks.values():
        native: dict[int, list[int]] = {}
        for index in members:
            line = page.words[index].source_line
            if line is not None:
                native.setdefault(line, []).append(index)
        if native and sum(map(len, native.values())) == len(members):
            result.extend(
                sorted(native[line], key=lambda index: page.words[index].bbox[0])
                for line in sorted(native)
            )
        else:
            result.extend(rows(page, members))
    return result


def reading_orders(page: Page) -> list[list[int]]:
    """The word orders a span is searched in.

    The first is the reader's order (:func:`releasegate_docai.pages.read_pdf`), line by
    line across the page. The second takes the PDF's text blocks one at a time and reads
    each block row by row, so a value that wraps inside one table cell or one stamp stays
    contiguous even when another column prints words on the same lines.
    """
    reader = list(range(len(page.words)))
    by_block = [index for row in block_rows(page) for index in row]
    return [reader] if by_block == reader else [reader, by_block]
