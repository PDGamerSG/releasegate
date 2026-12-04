"""Plain text from an HTML email body.

Used only when a message has no ``text/plain`` part. Block elements become line breaks,
and text inside ``<blockquote>`` is prefixed with ``>`` once per level, the way a mail
client quotes in plain text. That way the reply stripper treats an HTML quote exactly like
a plain-text one and never lets a citation point into it.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

_SKIPPED = frozenset({"head", "script", "style", "title", "template", "noscript"})
_BLOCKS = frozenset(
    {
        "address",
        "article",
        "blockquote",
        "center",
        "dd",
        "div",
        "dl",
        "dt",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "td",
        "th",
        "tr",
        "ul",
    }
)
_SPACE = re.compile(r"\s+")
_BLANK_RUNS = re.compile(r"\n{3,}")


class _TextRenderer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._line: list[str] = []
        self._line_depth = 0
        self._depth = 0
        self._skip = 0
        self._pre = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIPPED:
            self._skip += 1
        elif tag == "br":
            self._break(keep_empty=True)
        elif tag in _BLOCKS:
            self._break()
            if tag == "blockquote":
                self._depth += 1
            elif tag == "pre":
                self._pre += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br":
            self._break(keep_empty=True)
        elif tag in _BLOCKS:
            self._break()

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIPPED:
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCKS:
            self._break()
            if tag == "blockquote":
                self._depth = max(0, self._depth - 1)
            elif tag == "pre":
                self._pre = max(0, self._pre - 1)

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._pre:
            first, *rest = data.split("\n")
            self._add(first)
            for piece in rest:
                self._break(keep_empty=True)
                self._add(piece)
            return
        self._add(_SPACE.sub(" ", data))

    def close(self) -> None:
        super().close()
        self._break()

    def _add(self, text: str) -> None:
        if not self._line:
            self._line_depth = self._depth
            text = text.lstrip()
        if text:
            self._line.append(text)

    def _break(self, keep_empty: bool = False) -> None:
        line = "".join(self._line).strip()
        depth = self._line_depth if self._line else self._depth
        if line or keep_empty:
            prefix = "> " * depth
            self.lines.append(f"{prefix}{line}".rstrip())
        self._line = []


def html_to_text(html: str) -> str:
    """Readable text of an HTML body, with quoted blocks marked by ``>``."""
    renderer = _TextRenderer()
    renderer.feed(html)
    renderer.close()
    text = "\n".join(renderer.lines)
    return _BLANK_RUNS.sub("\n\n", text).strip("\n")


__all__ = ["html_to_text"]
