"""OCR for pages with no text layer (RG-038), through the Tesseract command-line tool.

A scanned or faxed page has no words in its text layer. :func:`releasegate_docai.pages.read_pdf`
renders such a page and passes the image here; the words come back in the same page model
as a text layer, with the recognizer's confidence on each word, so every extractor, the
grounding guard and the citations work on them unchanged. The rules then refuse to decide
on a value read below the policy's ``min_ocr_confidence``.

Tesseract runs as a subprocess, so no model is loaded into the service. It is used when
its binary is on the ``PATH`` (or named by ``RG_TESSERACT``); ``RG_OCR=off`` turns OCR off.
When OCR is off, missing or failing, the page keeps no words: the document is then
classified ``unknown`` and R10 holds the package until a person supplies a legible copy.
OCR never makes a page look more certain than it is.

Results are cached per document hash, page and resolution for the life of the process,
because each extractor reads the document again.
"""

from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from typing import Final

DPI: Final = 300
"""Rendering resolution for OCR. Tesseract is most accurate at about 300 dpi."""

TIMEOUT_SECONDS: Final = 60
LANGUAGE: Final = "eng"
MIN_WORD_CONFIDENCE: Final = 0.0
"""Words Tesseract rejects outright (confidence -1) are dropped; every other word is kept
with its confidence, and the rules decide what is too uncertain to rely on."""


@dataclass(frozen=True, slots=True)
class OcrWord:
    """One recognized word in image pixels, origin at the top-left."""

    left: int
    top: int
    width: int
    height: int
    text: str
    confidence: float
    """0 to 1."""
    block: int
    line: int
    """Part of a Tesseract line (see :data:`COLUMN_GAP`), counted across the page; it is
    also the word's block, so each part reads as a line of its own."""


def tesseract_path() -> str | None:
    """The Tesseract binary to run, or ``None`` when OCR is off or not installed."""
    if os.environ.get("RG_OCR", "").strip().lower() in {"off", "0", "false", "no"}:
        return None
    configured = os.environ.get("RG_TESSERACT", "").strip()
    if configured:
        return configured if shutil.which(configured) or os.path.isfile(configured) else None
    return shutil.which("tesseract")


def ocr_available() -> bool:
    return tesseract_path() is not None


COLUMN_GAP: Final = 2.5
"""A gap wider than this many word heights splits a Tesseract line in two. A stamp laid
over a form, or a two-column header, shares baselines with the text beside it, and
Tesseract reads both as one line; each part becomes its own block and line instead, as
a PDF text layer would give it."""


def _segments(words: list[tuple[tuple[int, int, int], OcrWord]]) -> list[OcrWord]:
    """``words`` with each Tesseract line split at wide gaps, one block per part."""
    result: list[OcrWord] = []
    previous: tuple[tuple[int, int, int], OcrWord] | None = None
    segment = -1
    for key, word in words:
        if previous is None or previous[0] != key:
            segment += 1
        else:
            last = previous[1]
            gap = word.left - (last.left + last.width)
            if gap > COLUMN_GAP * max(word.height, last.height, 1):
                segment += 1
        result.append(
            OcrWord(
                left=word.left,
                top=word.top,
                width=word.width,
                height=word.height,
                text=word.text,
                confidence=word.confidence,
                block=segment,
                line=segment,
            )
        )
        previous = (key, word)
    return result


def parse_tsv(tsv: str) -> list[OcrWord]:
    """The words of Tesseract's TSV output, in its reading order, each line split at
    wide gaps (:data:`COLUMN_GAP`)."""
    words: list[tuple[tuple[int, int, int], OcrWord]] = []
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row.get("level") != "5":
            continue
        text = (row.get("text") or "").strip()
        try:
            confidence = float(row.get("conf") or "-1")
            box = [int(row[k] or "0") for k in ("left", "top", "width", "height")]
            key = (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))
        except (KeyError, ValueError):
            continue
        if not text or confidence < MIN_WORD_CONFIDENCE:
            continue
        word = OcrWord(
            left=box[0],
            top=box[1],
            width=box[2],
            height=box[3],
            text=text,
            confidence=min(1.0, confidence / 100),
            block=key[0],
            line=0,
        )
        words.append((key, word))
    return _segments(words)


def recognize(png: bytes) -> list[OcrWord]:
    """The words Tesseract reads in a PNG image; empty when OCR is off or fails."""
    binary = tesseract_path()
    if binary is None or not png:
        return []
    try:
        completed = subprocess.run(
            [binary, "stdin", "stdout", "-l", LANGUAGE, "--psm", "3", "tsv"],
            input=png,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if completed.returncode != 0:
        return []
    return parse_tsv(completed.stdout.decode("utf-8", errors="replace"))


_lock = Lock()
_cache: dict[tuple[str, int, int], tuple[OcrWord, ...]] = {}
CACHE_PAGES: Final = 512


def recognize_page(
    sha256: str, page_number: int, dpi: int, render: Callable[[], bytes]
) -> list[OcrWord]:
    """:func:`recognize` on the rendered page, once per document hash, page and resolution
    in this process. A failed reading is not cached, so a later call tries again."""
    key = (sha256, page_number, dpi)
    with _lock:
        found = _cache.get(key)
    if found is not None:
        return list(found)
    words = tuple(recognize(render()))
    if words:
        with _lock:
            if len(_cache) >= CACHE_PAGES:
                _cache.pop(next(iter(_cache)))
            _cache[key] = words
    return list(words)


__all__ = [
    "DPI",
    "OcrWord",
    "ocr_available",
    "parse_tsv",
    "recognize",
    "recognize_page",
    "tesseract_path",
]
