"""Separate what a message says from what it quotes.

Replies carry earlier messages below them. A citation must point at what *this* message
says, never at a quoted line that someone else wrote earlier, because a closure or an
authorization only counts from its own author (SPEC §4.6, §4.10). :func:`new_spans`
returns the character ranges of the body that are new:

* everything from a reply header ("On <date>, <person> wrote:", "-----Original
  Message-----", an Outlook "From: ... Sent: ..." block, a line of underscores) to the end
  is quoted;
* lines starting with ``>`` are quoted wherever they are;
* a signature delimiter (``-- `` on its own line) ends the new text.
"""

from __future__ import annotations

import re

_REPLY_HEADER = re.compile(
    r"^(?:On\s.{3,200}?wrote:\s*$"
    r"|-{2,}\s*(?:Original|Forwarded) Message\s*-{2,}"
    r"|_{10,}\s*$"
    r"|Begin forwarded message:)",
    re.IGNORECASE,
)
_OUTLOOK_FROM = re.compile(r"^From:\s.+$", re.IGNORECASE)
_OUTLOOK_NEXT = re.compile(r"^(?:Sent|Date|To|Subject):\s", re.IGNORECASE)
_SIGNATURE = re.compile(r"^--\s?$")


def _lines(text: str) -> list[tuple[int, int, str]]:
    found: list[tuple[int, int, str]] = []
    start = 0
    for line in text.split("\n"):
        found.append((start, start + len(line), line))
        start += len(line) + 1
    return found


def _quoted_from(lines: list[tuple[int, int, str]]) -> int:
    """Index of the first line of the quoted tail, or ``len(lines)``."""
    for index, (_, _, line) in enumerate(lines):
        stripped = line.strip()
        if _REPLY_HEADER.match(stripped) or _SIGNATURE.match(line.rstrip("\r")):
            return index
        # A reply header may wrap over two lines ("On Thu, ... <a@b.example>" / "wrote:").
        if stripped.lower().startswith("on ") and index + 1 < len(lines):
            joined = f"{stripped} {lines[index + 1][2].strip()}"
            if _REPLY_HEADER.match(joined) and not stripped.endswith("."):
                return index
        if (
            _OUTLOOK_FROM.match(stripped)
            and index + 1 < len(lines)
            and _OUTLOOK_NEXT.match(lines[index + 1][2].strip())
        ):
            return index
    return len(lines)


def new_spans(text: str) -> list[tuple[int, int]]:
    """Character ranges of ``text`` that the message itself wrote, trimmed of blank edges."""
    lines = _lines(text)
    tail = _quoted_from(lines)
    spans: list[tuple[int, int]] = []
    current: list[tuple[int, int]] = []
    for start, end, line in lines[:tail]:
        if line.lstrip().startswith(">"):
            if current:
                spans.append((current[0][0], current[-1][1]))
                current = []
            continue
        current.append((start, end))
    if current:
        spans.append((current[0][0], current[-1][1]))
    trimmed: list[tuple[int, int]] = []
    for start, end in spans:
        chunk = text[start:end]
        lead = len(chunk) - len(chunk.lstrip())
        trail = len(chunk) - len(chunk.rstrip())
        if end - trail > start + lead:
            trimmed.append((start + lead, end - trail))
    return trimmed
