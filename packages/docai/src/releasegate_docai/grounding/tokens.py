"""Printed text to comparable tokens: the normalization behind the grounding guard.

A word is split into *segments* at layout punctuation (full stops, commas, colons,
semicolons, brackets, quotes and the like), and each segment into *tokens*: a number, a
run of letters, or one meaning-bearing symbol such as ``-``, ``/``, ``%`` or ``+``.

Two texts are compared token by token:

- Case is ignored and Unicode compatibility forms are folded (NFKC, then casefold).
- Every dash variant (hyphen, non-breaking hyphen, en dash, em dash, minus sign) reads as
  ``-``, and every slash variant as ``/``. Invisible format characters (soft hyphen,
  zero-width space) are ignored.
- Thousands separators inside a number are dropped, so ``3,200`` and ``3200`` are the same
  token. Nothing else about digits changes: ``3200``, ``32000`` and ``3200.0`` are three
  different tokens. A number is never matched approximately.
- Whitespace is not a token, so ``3200A`` and ``3200 A`` give the same tokens. Two numbers
  stay separate tokens, so ``26 23 00`` never reads as ``262300``.

A matched span may begin and end only at a segment edge. Inside a segment, letters,
digits and symbols are bound together, so the revision ``A`` never matches inside the tag
``SWGR-A``, and ``40H`` never matches inside the model number ``40H2``. Layout punctuation
does separate segments, so ``3`` matches inside ``Rev.3`` and ``Zielinski`` inside
``Zielinski,``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

TokenKind = Literal["number", "letters", "symbol"]

LAYOUT_PUNCTUATION = frozenset(".,:;!?()[]{}\"'`*|•·…“”‘’„«»")  # noqa: RUF001
"""Characters that separate segments and never take part in a comparison."""

_DASHES = "‐‑‒–—―−﹘﹣－"  # noqa: RUF001
_SLASHES = "⁄∕／"  # noqa: RUF001
_FOLD = str.maketrans({**dict.fromkeys(_DASHES, "-"), **dict.fromkeys(_SLASHES, "/")})

# A leading-dot decimal (".5") is not a number here: it would read the "3" of "Rev.3" as
# ".3". Thousands groups must be exactly three digits, so "1,2" stays two numbers.
_TOKEN_RE = re.compile(
    r"(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"|(?P<letters>[^\W\d_]+)"
    r"|(?P<space>\s+)"
    r"|(?P<other>.)",
    re.DOTALL,
)


@dataclass(frozen=True, slots=True)
class Token:
    """One comparable unit of printed text."""

    text: str
    """Comparison form: casefolded letters, a number without thousands separators, or
    one symbol."""
    kind: TokenKind
    start: int
    """Offset of the token's first character in the source text."""
    end: int
    """Offset just past the token's last character in the source text."""
    segment_start: bool
    """A span may begin here: the token opens its segment."""
    segment_end: bool
    """A span may end here: the token closes its segment."""


def _normalize(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Folded text, and for each of its characters the source range it came from.

    Each base character is folded together with the combining marks that follow it, so a
    decomposed accent folds the same way as a precomposed one.
    """
    chars: list[str] = []
    origins: list[tuple[int, int]] = []
    index = 0
    while index < len(text):
        end = index + 1
        while end < len(text) and unicodedata.combining(text[end]):
            end += 1
        for char in unicodedata.normalize("NFKC", text[index:end]).translate(_FOLD):
            if unicodedata.category(char) != "Cf":
                chars.append(char)
                origins.append((index, end))
        index = end
    return "".join(chars), origins


def tokenize(text: str) -> list[Token]:
    """The tokens of ``text`` in order, with their source offsets and segment edges."""
    normalized, origins = _normalize(text)
    found: list[tuple[str, TokenKind, int, int, bool]] = []
    closes: list[bool] = []
    opens_segment = True
    for match in _TOKEN_RE.finditer(normalized):
        piece = match.group()
        group = match.lastgroup
        if group == "space" or (group == "other" and piece in LAYOUT_PUNCTUATION):
            if closes:
                closes[-1] = True
            opens_segment = True
            continue
        if group == "number":
            kind: TokenKind = "number"
            comparable = piece.replace(",", "")
        elif group == "letters":
            kind = "letters"
            comparable = piece.casefold()
        else:
            kind = "symbol"
            comparable = piece
        start = origins[match.start()][0]
        end = origins[match.end() - 1][1]
        found.append((comparable, kind, start, end, opens_segment))
        closes.append(False)
        opens_segment = False
    if closes:
        closes[-1] = True
    return [
        Token(
            text=comparable, kind=kind, start=start, end=end, segment_start=opens, segment_end=close
        )
        for (comparable, kind, start, end, opens), close in zip(found, closes, strict=True)
    ]


def comparable(text: str) -> tuple[str, ...]:
    """The comparison form of ``text``: its token texts, in order."""
    return tuple(token.text for token in tokenize(text))
