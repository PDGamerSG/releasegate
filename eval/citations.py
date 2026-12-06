"""Citation accuracy: is a cited quote printed where the citation says it is?

The runner checks every document citation of every envelope it scores. A citation names
its document by sha256, so the check opens the file with that hash from the corpus
manifests and looks for the quote:

* a PDF page, inside the cited box when there is one (the grounding guard's own matcher,
  with the box one point larger on every side, as the extractors ground it, so a box
  rounded to whole points still holds the words on its edge);
* a spreadsheet row, in any cell of that row on the cited sheet;
* an email, in one of its headers, its subject or its body;
* a P6 schedule, in the named table, line and field.

Anything else, or a file the manifests do not list, is not checked (``None``), so it
neither helps nor hurts the score.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from releasegate_core.enums import EvidenceKind
from releasegate_core.evidence import Evidence
from releasegate_docai.extract.reader import padded
from releasegate_docai.extract.schedule.xer import XerError, parse_xer
from releasegate_docai.grounding.guard import is_grounded_in
from releasegate_docai.grounding.match import find_in_text
from releasegate_docai.mail import MailError, parse_mail
from releasegate_docai.pages import read_pdf
from releasegate_docai.sheets.model import SpreadsheetError
from releasegate_docai.sheets.read import read_spreadsheet

_SPACE = re.compile(r"\s+")


def manifest_index(documents: Path) -> dict[str, Path]:
    """Every file the project manifests under ``documents`` list, by sha256."""
    index: dict[str, Path] = {}
    for manifest in sorted(documents.glob("*/manifest.json")):
        project = manifest.parent
        listed = json.loads(manifest.read_text(encoding="utf-8"))
        for entry in listed.get("files", []):
            index[entry["sha256"]] = project / entry["path"]
    return index


def _normal(text: str) -> str:
    return _SPACE.sub(" ", text).strip().casefold()


def _in_sheet(evidence: Evidence, path: Path, data: bytes) -> bool:
    try:
        book = read_spreadsheet(path.name, data)
    except SpreadsheetError:
        return False
    sheets = [s for s in book.sheets if evidence.sheet is None or s.name == evidence.sheet]
    quote = _normal(evidence.quote)
    for sheet in sheets:
        row = " ".join(c.text for c in sheet.cells if c.row == evidence.row)
        if quote in _normal(row):
            return True
    return False


def _in_mail(evidence: Evidence, path: Path, data: bytes) -> bool:
    try:
        message = parse_mail(data, file_name=path.name)
    except MailError:
        return False
    # A date or sender is cited from its header, verbatim, so the headers count too.
    text = "\n".join([*message.headers.values(), message.subject or "", message.body.text])
    return _normal(evidence.quote) in _normal(text)


def _in_xer(evidence: Evidence, data: bytes) -> bool | None:
    if evidence.sheet is None or evidence.row is None or evidence.column is None:
        return None
    try:
        schedule = parse_xer(data)
    except XerError:
        return False
    for row in schedule.rows(evidence.sheet):
        if row.line == evidence.row:
            return bool(find_in_text(evidence.quote, row.get(evidence.column)))
    return False


def citation_found(evidence: Evidence, index: dict[str, Path]) -> bool | None:
    """Whether the quote is where the citation says; ``None`` when it cannot be checked."""
    if evidence.kind is not EvidenceKind.DOCUMENT or evidence.sha256 is None:
        return None
    path = index.get(evidence.sha256)
    if path is None or not path.is_file():
        return None
    data = path.read_bytes()
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        region = padded(evidence.bbox) if evidence.bbox is not None else None
        return is_grounded_in(evidence.model_copy(update={"bbox": region}), read_pdf(data))
    if suffix in {".xlsx", ".csv"} and evidence.row is not None:
        return _in_sheet(evidence, path, data)
    if suffix in {".eml", ".msg"}:
        return _in_mail(evidence, path, data)
    if suffix == ".xer":
        return _in_xer(evidence, data)
    return None
