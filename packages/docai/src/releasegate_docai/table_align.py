"""Borderless tables rebuilt from the word model by column alignment.

Many forms print label and value columns with no rules, or with only a thin rule under
each row, which a vector-based finder cannot see as a grid. Here a table is read from the
words alone:

1. Each line is cut into segments wherever two neighbouring words are further apart than
   :data:`GAP` word heights. Inside a phrase, words are a space apart; between columns
   the gap is much wider.
2. A line with two or more segments starts a table. Its segment starts become the
   column starts.
3. The next line with two or more segments is another row of that table when it is no
   more than :data:`ROW_GAP` word heights below, and each of its segments starts at a
   column start (within :data:`ALIGN` word heights) and ends before the next column.
4. A line closer than :data:`WRAP_GAP` word heights whose segments align the same way is
   wrapped text, and its words join the cells of the row above, but only where the line
   above ran out of room: its first word would not have fitted after the text above it.
   A short note printed under the last row is not mistaken for a wrapped label.
5. Anything else ends the table. A result needs two rows and two columns.

The rule is deliberately strict. A paragraph that drifts across a column, or a row whose
cells do not line up, ends the table rather than being forced into it. A cell is then
missing, which extraction reports, instead of holding words that belong elsewhere.
Measured in word heights, the thresholds do not depend on the font size.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from statistics import median

from releasegate_docai.pages import Word
from releasegate_docai.table_grid import Grid, Slot

GAP = 1.0
"""Two words further apart than this many word heights sit in different cells."""
ALIGN = 0.4
"""A segment starting within this many word heights of a column start is in that column."""
ROW_GAP = 1.2
"""A row further below the previous one than this many word heights ends the table."""
WRAP_GAP = 0.45
"""A line closer than this many word heights below the previous one is wrapped text."""


def _height(words: Sequence[Word]) -> float:
    return median(w.bbox[3] - w.bbox[1] for w in words)


@dataclass(frozen=True)
class _Segment:
    words: list[Word]

    @property
    def x0(self) -> float:
        return self.words[0].bbox[0]

    @property
    def x1(self) -> float:
        return max(w.bbox[2] for w in self.words)


def segments(line: Sequence[Word]) -> list[_Segment]:
    """A line, left to right, cut at every gap wider than :data:`GAP` word heights."""
    ordered = sorted(line, key=lambda w: w.bbox[0])
    limit = GAP * _height(ordered)
    parts: list[list[Word]] = [[ordered[0]]]
    for previous, word in pairwise(ordered):
        if word.bbox[0] - previous.bbox[2] > limit:
            parts.append([word])
        else:
            parts[-1].append(word)
    return [_Segment(part) for part in parts]


@dataclass
class _Block:
    """A table being read: its column starts and, per row, the words of each column."""

    starts: list[float]
    height: float
    rows: list[list[list[Word]]] = field(default_factory=list[list[list[Word]]])
    bottom: float = 0.0
    ends: dict[int, float] = field(default_factory=dict[int, float])
    """Where the text of each column ends on the most recent line that printed in it."""

    @classmethod
    def open(cls, line: list[_Segment]) -> _Block:
        words = [w for segment in line for w in segment.words]
        block = cls(starts=[s.x0 for s in line], height=_height(words))
        block.add_row(line, list(range(len(line))))
        return block

    def place(self, line: list[_Segment]) -> list[int] | None:
        """The column of each segment, or ``None`` if any segment is out of line."""
        tolerance = ALIGN * self.height
        columns: list[int] = []
        for segment in line:
            column = next(
                (c for c, x in enumerate(self.starts) if abs(segment.x0 - x) <= tolerance), None
            )
            if column is None or (columns and column <= columns[-1]):
                return None
            following = self.starts[column + 1] if column + 1 < len(self.starts) else None
            if following is not None and segment.x1 >= following - tolerance:
                return None
            columns.append(column)
        return columns

    def gap(self, line: list[_Segment]) -> float:
        return min(w.bbox[1] for s in line for w in s.words) - self.bottom

    def add_row(self, line: list[_Segment], columns: list[int]) -> None:
        self.rows.append([[] for _ in self.starts])
        self.ends = {}
        self.extend(line, columns)

    def extend(self, line: list[_Segment], columns: list[int]) -> None:
        for segment, column in zip(line, columns, strict=True):
            self.rows[-1][column].extend(segment.words)
            self.ends[column] = segment.x1
        self.bottom = max(self.bottom, *(w.bbox[3] for s in line for w in s.words))

    def right_edge(self, column: int) -> float:
        """How far text in a column can run: up to the gap before the next column, or for
        the last column as far as any of its text runs."""
        if column + 1 < len(self.starts):
            return self.starts[column + 1] - GAP * self.height
        return max(w.bbox[2] for row in self.rows for w in row[column])

    def wraps(self, line: list[_Segment], columns: list[int]) -> bool:
        """Whether every segment continues text that ran out of room on the line above."""
        for segment, column in zip(line, columns, strict=True):
            end = self.ends.get(column)
            if end is None:
                return False
            first = segment.words[0].bbox
            if end + (first[2] - first[0]) < self.right_edge(column) - ALIGN * self.height:
                return False
        return True

    def take(self, line: list[_Segment]) -> bool:
        """Add the line as a row or as wrapped text; ``False`` if it does not belong."""
        columns = self.place(line)
        if columns is None:
            return False
        gap = self.gap(line)
        if len(line) >= 2 and gap <= ROW_GAP * self.height:
            self.add_row(line, columns)
            return True
        if gap <= WRAP_GAP * self.height and self.wraps(line, columns):
            self.extend(line, columns)
            return True
        return False

    def grid(self) -> Grid:
        """Cells spanning their column's text extent and their row's height."""
        lefts = [
            min((w.bbox[0] for r in self.rows for w in r[c]), default=x)
            for c, x in enumerate(self.starts)
        ]
        rights = [
            max((w.bbox[2] for r in self.rows for w in r[c]), default=lefts[c])
            for c in range(len(self.starts))
        ]
        grid: Grid = []
        for row in self.rows:
            words = [w for cell in row for w in cell]
            top = min(w.bbox[1] for w in words)
            bottom = max(w.bbox[3] for w in words)
            grid.append(
                [
                    Slot(bbox=(lefts[c], top, rights[c], bottom), words=_reading_order(cell))
                    for c, cell in enumerate(row)
                ]
            )
        return grid


def _reading_order(words: list[Word]) -> list[Word]:
    return sorted(words, key=lambda w: (w.line, w.bbox[0]))


def aligned_grids(lines: Sequence[Sequence[Word]]) -> list[Grid]:
    """Every borderless table among the lines, which must run top to bottom.

    Words already claimed by a ruled table should be left out of ``lines`` by the caller.
    Grids with fewer than two rows or columns are returned too; the caller drops them.
    """
    grids: list[Grid] = []
    block: _Block | None = None
    for words in lines:
        if not words:
            continue
        line = segments(words)
        if block is not None and block.take(line):
            continue
        if block is not None:
            grids.append(block.grid())
        block = _Block.open(line) if len(line) >= 2 else None
    if block is not None:
        grids.append(block.grid())
    return grids
