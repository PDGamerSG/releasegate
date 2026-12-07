"""Document classifier: which kind of project document a file is.

Three steps, cheapest first:

1. **Format.** A Primavera P6 XER export or a Microsoft Project XML file is a schedule.
2. **Cues.** Weighted, case-insensitive phrases in the title zone (the first lines, or an
   email's subject) and in the body. The confidence comes from the evidence: how strong
   the best type's cues are and how far ahead of the runner-up it is.
3. **Model.** When the cues are weak, Haiku reads the text through the ``classify``
   prompt and must quote the words that identify the type. The answer is kept only if
   that quote is in the document (the grounding guard); agreement with the cues raises
   the confidence.

Anything below :data:`ACCEPT` is returned as ``unknown`` with a reason, never forced into
a type. A file with no readable text (a scan before OCR, a photo) is ``unknown`` too.
"""

from __future__ import annotations

import email
import io
import re
from dataclasses import dataclass
from email import policy
from email.message import EmailMessage
from pathlib import PurePath
from typing import Annotated, Literal

import openpyxl
from pydantic import BaseModel, ConfigDict, Field

from releasegate_core.enums import DocType
from releasegate_core.envelope import ModelUsage
from releasegate_docai.llm.client import ModelClient, text_block
from releasegate_docai.llm.errors import ModelError
from releasegate_docai.llm.prompts import Prompt
from releasegate_docai.pages import Page, read_pdf

ACCEPT = 0.6
"""Lowest confidence returned as a type; anything below is ``unknown``."""
STRONG_SCORE = 8.0
"""A cue score at which strength stops adding confidence."""
MIN_SCORE = 3.0
TITLE_LINES = 12
MODEL_TEXT_CHARS = 6000
MODEL_AGREES = 0.85
MODEL_ALONE = 0.65

Method = Literal["format", "cues", "model", "none"]
SourceKind = Literal["pdf", "email", "spreadsheet", "schedule", "image", "other"]


class Classification(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    doc_type: DocType
    confidence: Annotated[float, Field(ge=0, le=1)]
    method: Method
    evidence: str | None = None
    """Verbatim text that identified the type."""
    reason: str | None = None
    """Why the result is ``unknown``."""
    usage: ModelUsage | None = None


@dataclass(frozen=True)
class DocumentText:
    kind: SourceKind
    title: str
    body: str

    @property
    def readable(self) -> bool:
        return bool(self.title.strip() or self.body.strip())


@dataclass(frozen=True)
class Cue:
    pattern: re.Pattern[str]
    weight: float
    title_only: bool = False


def _cue(pattern: str, weight: float, title_only: bool = False) -> Cue:
    return Cue(re.compile(pattern, re.IGNORECASE | re.MULTILINE), weight, title_only)


# Title cues are headings; body cues are vocabulary that a type uses and others rarely do.
CUES: dict[DocType, tuple[Cue, ...]] = {
    DocType.PURCHASE_ORDER: (
        _cue(r"purchase order\s*$", 8, title_only=True),
        _cue(r"^\s*purchase order\b(?! PO-)", 8, title_only=True),
        _cue(r"\b(po number|order no\.?|amendment no\.)", 2),
        _cue(r"\b(schedule a\b|equipment data|terms and conditions of purchase)", 2),
        _cue(r"\b(ship to|delivery required by|required on site|buyer contact)\b", 1),
    ),
    DocType.SUBMITTAL: (
        _cue(r"\b(shop drawing|technical data|product data) submittal\b", 8, title_only=True),
        _cue(r"^\s*submittal\b(?! review comments)", 2, title_only=True),
        _cue(r"\bshop drawing review\b", 2),
        _cue(r"\b(sheet index|drawing list|bill of materials|one-line diagram)\b", 2),
        _cue(r"\brevision history\b", 2),
        _cue(r"\bdeviations from the contract documents\b", 3),
        _cue(r"\b(issued for review|submittal no\.?)\b", 1),
    ),
    DocType.TRANSMITTAL: (
        _cue(r"\b(letter of transmittal|document transmittal|transmittal)\b", 8, title_only=True),
        _cue(r"\b(we enclose|these are transmitted|transmitted for|for approval)\b", 2),
        _cue(r"\btransmittal no\.?\b", 2),
    ),
    DocType.REVIEW_COMMENTS: (
        _cue(r"^\s*(submittal )?review comments\s*$", 8, title_only=True),
        _cue(r"^\s*memorandum\s*$", 3, title_only=True),
        _cue(r"\b(our comments are listed below|respond to each comment)\b", 4),
        _cue(r"\bre: shop drawing review\b", 4),
        _cue(r"\bcontractor response\b", 2),
    ),
    DocType.QUOTE: (
        _cue(r"^\s*(quotation|quote|proposal|price quotation)\s*$", 8, title_only=True),
        _cue(r"\b(quote no\.?|our reference)\b", 2),
        _cue(r"\b(pleased to offer|thank you for your enquiry|thank you for your inquiry)\b", 4),
        _cue(r"\b(valid until|validity|aro\b|ex works|fca)\b", 1),
        _cue(r"\bunit price\b", 1),
    ),
    DocType.CONTRACT: (
        _cue(r"\bexcerpt from contract\b", 8, title_only=True),
        _cue(
            r"^\s*(?:release hold (?:notice|letter)|notice of (?:a )?release hold"
            r"|contract administrat(?:or|ion) letter)\b",
            12,
            title_only=True,
        ),
        _cue(r"\b(general conditions|agreement)\b", 2, title_only=True),
        _cue(r"\border of precedence\b", 2),
        _cue(r"^\s*article \d", 2),
    ),
    DocType.ADDENDUM: (
        _cue(r"^\s*addendum( no\.?\s*\d+)?\s*$", 8, title_only=True),
        _cue(r"\bthis addendum (modifies|governs|amends)\b", 4),
    ),
    DocType.DELEGATION: (
        _cue(r"^\s*delegation of authority\s*$", 8),
        _cue(r"\bdelegation of (authority|signing authority|approval authority)\b", 4, True),
        _cue(r"\bdelegate to\b.*\bauthority\b", 4),
        _cue(r"\b(i|we),? .{0,60}\bdelegate\b", 3),
        _cue(r"\b(has|have) my (sign-off|authority|approval authority) to approve\b", 4),
        _cue(r"\b(while i am away|while i'm away|in my absence|acting on my behalf)\b", 2),
        _cue(r"\bdelegation\b", 2, title_only=True),
    ),
    DocType.AUTHORITY_MATRIX: (
        _cue(r"\b(approval )?authority matrix\b", 8, title_only=True),
        _cue(r"\b(approval authority|signing authority|delegation limits?)\b", 2),
    ),
    DocType.PD_LOG: (
        _cue(r"\b(procurement and delivery|procurement & delivery|p&d) log\b", 8, title_only=True),
        _cue(r"\bprocurement log\b", 6, title_only=True),
        _cue(r"\b(data date|lead time|required on site|need date)\b", 1),
    ),
    DocType.EARLY_RELEASE: (
        _cue(r"\b(authori[sz]ed|authori[sz]e) (you )?to release\b", 6),
        _cue(r"\bproceed with (fabrication|manufacture|production)\b", 6),
        _cue(r"\b(this|the) authori[sz]ation is valid\b", 4),
        _cue(r"\b(partial|early) release\b", 1),
        _cue(r"\bnot approval of the submittal\b", 3),
    ),
    DocType.RFI: (
        _cue(r"\brequest for information\b", 8, title_only=True),
        _cue(r"^\s*rfi\b", 6, title_only=True),
    ),
}

DECISIVE = 6.0
"""An email is another type (an early-release authorization, a delegation) only when that
type's cues reach this score; otherwise it is a plain email."""
EMAIL_CONFIDENCE = 0.9


def _normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def _strip_quoted(body: str) -> str:
    """An email body without the quoted earlier messages."""
    kept: list[str] = []
    for line in body.splitlines():
        if line.startswith(">"):
            continue
        if re.match(r"^On .{5,120} wrote:\s*$", line):
            break
        kept.append(line)
    return "\n".join(kept)


def _email_text(data: bytes) -> DocumentText:
    message = email.message_from_bytes(data, policy=policy.default)
    subject = str(message.get("subject") or "")
    part = message.get_body(preferencelist=("plain",))
    body = _strip_quoted(str(part.get_content())) if isinstance(part, EmailMessage) else ""
    first = "\n".join(body.strip().splitlines()[:3])
    return DocumentText("email", f"{subject}\n{first}", body)


def _spreadsheet_text(data: bytes) -> DocumentText:
    book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    titles: list[str] = []
    lines: list[str] = []
    for sheet in book.worksheets:
        titles.append(sheet.title)
        for number, row in enumerate(sheet.iter_rows(values_only=True)):
            cells = [str(c) for c in row if c is not None]
            if cells:
                lines.append(" ".join(cells))
                if number < 4:
                    titles.append(" ".join(cells))
    book.close()
    return DocumentText("spreadsheet", "\n".join(titles), "\n".join(lines))


_OCR_EDGE = re.compile(r"^[^\w\[(]+|[^\w).%\]]+$")
"""Specks a scanner leaves at the edge of a line (``. ADDENDUM NO. 3``, ``| Submittal``)."""


def _page_text(page: Page) -> str:
    text = page.text()
    if page.source != "ocr":
        return text
    return "\n".join(_OCR_EDGE.sub("", line) for line in text.splitlines())


def _pdf_text(data: bytes) -> DocumentText:
    pages = read_pdf(data)
    if not any(page.words for page in pages):
        return DocumentText("pdf", "", "")
    first = _page_text(pages[0]).splitlines()[:TITLE_LINES]
    return DocumentText("pdf", "\n".join(first), "\n".join(_page_text(p) for p in pages))


def document_text(name: str, data: bytes) -> DocumentText:
    """The title zone and body text of a file, by its format."""
    suffix = PurePath(name).suffix.casefold()
    if suffix == ".pdf":
        try:
            return _pdf_text(data)
        except ValueError:
            return DocumentText("pdf", "", "")
    if suffix == ".eml":
        return _email_text(data)
    if suffix in {".xlsx", ".xlsm"}:
        return _spreadsheet_text(data)
    if suffix in {".xer", ".xml"}:
        head = data[:4000].decode("utf-8", errors="replace")
        return DocumentText("schedule", head.splitlines()[0] if head else "", head)
    if suffix in {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic"}:
        return DocumentText("image", "", "")
    text = data[:20000].decode("utf-8", errors="replace")
    return DocumentText("other", "\n".join(text.splitlines()[:TITLE_LINES]), text)


def _is_schedule(name: str, text: DocumentText) -> str | None:
    suffix = PurePath(name).suffix.casefold()
    if suffix == ".xer" and text.title.startswith("ERMHDR"):
        return text.title.strip()
    if suffix == ".xml" and "schemas.microsoft.com/project" in text.body:
        return "http://schemas.microsoft.com/project"
    return None


@dataclass(frozen=True)
class Scored:
    doc_type: DocType
    score: float
    evidence: str | None


def score(text: DocumentText) -> list[Scored]:
    """Every type's cue score, best first."""
    results: list[Scored] = []
    for doc_type, cues in CUES.items():
        total = 0.0
        evidence: str | None = None
        best = 0.0
        for cue in cues:
            zone = text.title if cue.title_only else f"{text.title}\n{text.body}"
            found = cue.pattern.search(zone)
            if found is None:
                continue
            total += cue.weight
            if cue.weight > best:
                best = cue.weight
                evidence = _line_of(zone, found.start(), found.end())
        results.append(Scored(doc_type, total, evidence))
    return sorted(results, key=lambda s: -s.score)


def _line_of(text: str, start: int, end: int) -> str:
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    return text[line_start : len(text) if line_end < 0 else line_end].strip()


def cue_confidence(best: float, runner_up: float) -> float:
    """Strength of the best type's cues times its lead over the runner-up."""
    if best < MIN_SCORE:
        return 0.0
    strength = min(1.0, best / STRONG_SCORE)
    lead = best / (best + runner_up)
    return round(strength * lead, 3)


class ModelAnswer(BaseModel):
    """What the model returns: a type and the words that show it."""

    model_config = ConfigDict(extra="forbid")

    doc_type: DocType
    evidence: Annotated[str, Field(description="Verbatim words from the document that show it")]


class Classifier:
    def __init__(self, client: ModelClient | None = None, prompt: Prompt | None = None) -> None:
        if (client is None) != (prompt is None):
            raise ValueError("pass both a model client and the classify prompt, or neither")
        self.client = client
        self.prompt = prompt

    def classify(self, name: str, data: bytes) -> Classification:
        text = document_text(name, data)
        schedule = _is_schedule(name, text)
        if schedule is not None:
            return Classification(
                doc_type=DocType.SCHEDULE, confidence=1.0, method="format", evidence=schedule
            )
        if not text.readable:
            return _unknown(f"no readable text in this {text.kind}; it needs OCR or a person")
        ranked = score(text)
        best, runner_up = ranked[0], ranked[1]
        if text.kind == "email" and best.score < DECISIVE:
            return Classification(
                doc_type=DocType.EMAIL,
                confidence=EMAIL_CONFIDENCE,
                method="format",
                evidence=text.title.splitlines()[0] if text.title else None,
            )
        confidence = cue_confidence(best.score, runner_up.score)
        if confidence >= ACCEPT:
            return Classification(
                doc_type=best.doc_type,
                confidence=confidence,
                method="cues",
                evidence=best.evidence,
            )
        if self.client is None or self.prompt is None:
            return _unknown(
                f"cues are weak (confidence {confidence:.2f}) and no model fallback is set",
                confidence,
            )
        return self._ask_model(text, best if best.score >= MIN_SCORE else None, confidence)

    def _ask_model(
        self, text: DocumentText, cue_best: Scored | None, cues: float
    ) -> Classification:
        if self.client is None or self.prompt is None:
            raise ValueError("no model fallback is set")
        document = f"{text.title}\n\n{text.body}"[:MODEL_TEXT_CHARS]
        try:
            result = self.client.call(
                self.prompt, content=[text_block(document)], output=ModelAnswer
            )
        except ModelError as error:
            return _unknown(f"cues are weak and the model gave no usable answer: {error}", cues)
        answer = result.data
        if answer.doc_type is DocType.UNKNOWN:
            return _unknown("the model could not tell the type", cues, result.usage)
        quote = _normalize(answer.evidence)
        if len(quote) < 4 or quote not in _normalize(document):
            return _unknown("the model's evidence is not in the document text", cues, result.usage)
        agrees = cue_best is not None and cue_best.doc_type is answer.doc_type
        return Classification(
            doc_type=answer.doc_type,
            confidence=MODEL_AGREES if agrees else MODEL_ALONE,
            method="model",
            evidence=answer.evidence,
            usage=result.usage,
        )


def _unknown(
    reason: str, confidence: float = 0.0, usage: ModelUsage | None = None
) -> Classification:
    return Classification(
        doc_type=DocType.UNKNOWN,
        confidence=min(confidence, ACCEPT - 0.001) if confidence else 0.0,
        method="none",
        reason=reason,
        usage=usage,
    )
