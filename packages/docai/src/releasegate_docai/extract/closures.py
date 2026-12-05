"""Responses to review notes: emails and letters that close a note or keep it open.

A response is read sentence by sentence from the text its author wrote. In an email that
is the message's new text only (:attr:`~releasegate_docai.mail.MailBody.new_spans`): a
quoted earlier message never counts as this author's word. Each sentence that takes a
stance on a note becomes part of a :class:`~releasegate_core.records.NoteClosure`:

* **closes** (``closes=True``): "comment 1 ... is closed", "is now resolved";
* **keeps open** (``closes=False``): "remains open", "is not closed", "does not yet
  address comment 1", "reopened";
* **unclear** (``closes=None``): a closure that depends on something ("will be closed
  once the revised sheet is received") or is only possible ("can be closed").

A request ("Please confirm comment 1 can be closed", any question) is not a response and
gives no record. Wording is matched literally; nothing is inferred from tone.

**Which notes.** Note numbers come from the sentence ("comment 1", "notes 2 and 3",
"items 1 to 3"), else from the rest of the new text, else from the subject. A response
that names no note is reported, not attached to every note.

**Coverage.** A closing sentence that limits itself ("partially", "except", "only") has
``full_coverage=False``; an unqualified "is closed" has ``True``; anything else ``None``.

**Who and when.** ``closed_by`` is the sender's display name (cited from the ``From``
header), or for a letter the name under the sign-off. ``closer_role`` is read only from
the line under that name in the sign-off, when it names a project role. ``closed_at`` is
the email's ``Date`` header; a letter's printed date goes to ``closure_date``. Whether the
closer may close the note is decided by the rules (``track_review_notes``), never here.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from pathlib import PurePath

from releasegate_core.enums import Role
from releasegate_core.records import ClosureSource, ExtractionIssue, Grounded, NoteClosure
from releasegate_docai.dates import find_dates
from releasegate_docai.extract.labels import normalize_label
from releasegate_docai.extract.po import normalize_revision
from releasegate_docai.grounding import GroundingReport, SourcePages, ground, ground_text
from releasegate_docai.mail import MailError, MailMessage, parse_mail
from releasegate_docai.mail.msg import OLE_MAGIC
from releasegate_docai.pages import Page, read_pdf


class Stance(StrEnum):
    CLOSES = "closes"
    KEEPS_OPEN = "keeps_open"
    UNCLEAR = "unclear"


_FLAGS = re.IGNORECASE
_EN_DASH = chr(0x2013)
_REQUEST = re.compile(
    r"\b(?:please|kindly)\s+(?:\w+\s+){0,2}?"
    r"(?:confirm|advise|close|review|verify|check|let\s+(?:me|us)\s+know)\b"
    r"|\b(?:can|could|would|will)\s+you\b"
    r"|\brequest(?:s|ing|ed)?\s+(?:the\s+)?(?:closure|close|you)\b",
    _FLAGS,
)
_KEEPS_OPEN = re.compile(
    r"\b(?:remains?|remaining|still|stays?|is|are|kept|keep|left)\s+open\b"
    r"|\bre-?open(?:s|ed|ing)?\b"
    r"|\bnot\s+(?:yet\s+|been\s+)?(?:closed|resolved|accepted)\b"
    r"|\bcannot\s+(?:yet\s+)?be\s+closed\b"
    r"|\b(?:does|do|did)\s+not\s+(?:yet\s+)?(?:address|resolve|close)\b",
    _FLAGS,
)
_CLOSES = re.compile(
    r"\b(?:is|are|been|be|as|now|hereby|considered|deemed|marked)\s+"
    r"(?:now\s+|hereby\s+|considered\s+|deemed\s+)?(?:closed|resolved)\b"
    r"|\bclosed\s+out\b"
    r"|\b(?:we|i)\s+(?:hereby\s+)?close\b"
    r"|\bresolves\s+(?:it|this|them|the\s+(?:comment|note|item))\b"
    r"|\b(?:response|correction|revision|resolution)s?\s+(?:\w+\s+){0,4}?(?:is|are)\s+accepted\b"
    r"|\bno\s+further\s+action\s+(?:is\s+)?(?:needed|required)\b",
    _FLAGS,
)
_TENTATIVE = re.compile(
    r"\b(?:once|when|if|after|provided|subject\s+to|pending|upon|until|unless)\b"
    r"|\b(?:will|would|should|could|might)\s+(?:then\s+)?be\s+(?:\w+\s+)?(?:closed|resolved)\b",
    _FLAGS,
)
_PARTIAL = re.compile(
    r"\b(?:partially|partly|in\s+part|except|excepting|other\s+than|apart\s+from|"
    r"with\s+the\s+exception|remainder|only)\b",
    _FLAGS,
)
_NOTE_REF = re.compile(
    r"\b(?:review\s+)?(?:comments?|notes?|items?)\s+(?:nos?\.?\s*|numbers?\s+|#\s*)?"
    r"(?P<list>\d{1,3}[a-z]?(?:\s*(?:,|and|&|to|through|-|\u2013)\s*\d{1,3}[a-z]?)*)\b",
    _FLAGS,
)
_SUBMITTAL_LABELLED = re.compile(
    r"\bsubmittal(?:\s+(?:no\.?|number|#))?\s*[:#]?\s*"
    r"(?P<number>\d{2}\s?\d{2}\s?\d{2}(?:[.-]\d{1,4})+|[A-Z0-9][A-Z0-9./-]*\d[A-Z0-9./-]*)",
    _FLAGS,
)
_SUBMITTAL_CSI = re.compile(r"\b(?P<number>\d{2}\s\d{2}\s\d{2}-\d{2,4})\b")
_REVISION = re.compile(
    r"\brev(?:ision)?\b\.?\s*(?:no\.?\s*)?[:#]?\s*(?P<revision>[A-Z0-9]{1,3})\b", _FLAGS
)
_SENTENCE_END = re.compile(r"(?<=[.!?])(?<![Nn]o\.)(?<![Rr]ev\.)\s+|\n[ \t]*\n")
_VALEDICTION = re.compile(
    r"^(?:best\s+|kind\s+|warm\s+)?(?:regards|thanks|thank\s+you|sincerely|cheers)"
    r"(?:\s+\w+)?,?$",
    _FLAGS,
)
_DATE_LINE = re.compile(r"^date\s*:?\s*(?P<text>.+)$", _FLAGS)

ROLE_WORDS: dict[str, Role] = {
    **{normalize_label(role.value): role for role in Role},
    "eor": Role.ENGINEER_OF_RECORD,
    "owner s representative": Role.OWNER_REPRESENTATIVE,
    "owners representative": Role.OWNER_REPRESENTATIVE,
    "owner s rep": Role.OWNER_REPRESENTATIVE,
}
"""Printed role titles, by :func:`normalize_label`, to project roles."""


@dataclass(slots=True)
class NoteClosuresExtraction:
    """The note responses read from one email or letter."""

    closures: list[NoteClosure] = field(default_factory=list[NoteClosure])
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


@dataclass(frozen=True, slots=True)
class Statement:
    """One sentence that takes a stance on review notes."""

    text: str
    start: int
    end: int
    stance: Stance
    partial: bool
    numbers: tuple[str, ...]


# --- Reading the text ----------------------------------------------------------------


def note_numbers(text: str) -> list[str]:
    """Note numbers a text names: ``"comments 1 to 3 and 5"`` gives ``1, 2, 3, 5``."""
    found: list[str] = []
    for match in _NOTE_REF.finditer(text):
        parts = re.split(r"\s*(,|and|&|to|through|-|\u2013)\s*", match.group("list"))
        values, joins = parts[0::2], parts[1::2]
        for index, value in enumerate(values):
            joint = joins[index - 1].lower() if index else ""
            previous = values[index - 1] if index else ""
            if joint in {"to", "through", "-", _EN_DASH} and previous.isdigit() and value.isdigit():
                low, high = int(previous), int(value)
                if low < high <= low + 50:
                    found.extend(str(n) for n in range(low + 1, high + 1))
                    continue
            found.append(value.lower())
    return list(dict.fromkeys(found))


def role_of(text: str) -> Role | None:
    """The project role a printed title names, or ``None``."""
    return ROLE_WORDS.get(normalize_label(text))


def _sentences(text: str, start: int, end: int) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    position = start
    for match in _SENTENCE_END.finditer(text, start, end):
        spans.append((position, match.start()))
        position = match.end()
    spans.append((position, end))
    return [(a, b) for a, b in spans if text[a:b].strip()]


def _stance(sentence: str) -> Stance | None:
    if _REQUEST.search(sentence) or sentence.rstrip().endswith("?"):
        return None
    if _KEEPS_OPEN.search(sentence):
        return Stance.KEEPS_OPEN
    if _CLOSES.search(sentence):
        return Stance.UNCLEAR if _TENTATIVE.search(sentence) else Stance.CLOSES
    return None


def statements(
    text: str, spans: Sequence[tuple[int, int]], fallback: Sequence[str] = ()
) -> list[Statement]:
    """Every sentence of ``text`` inside ``spans`` that closes, keeps open or tentatively
    closes a note. A sentence naming no note takes the notes the rest of the text names,
    then ``fallback`` (an email's subject)."""
    found: list[Statement] = []
    named = [n for a, b in spans for n in note_numbers(text[a:b])] or list(fallback)
    for a, b in spans:
        for start, end in _sentences(text, a, b):
            sentence = text[start:end].strip()
            stance = _stance(sentence)
            if stance is None:
                continue
            offset = text.index(sentence, start)
            numbers = note_numbers(sentence) or list(dict.fromkeys(named))
            found.append(
                Statement(
                    text=sentence,
                    start=offset,
                    end=offset + len(sentence),
                    stance=stance,
                    partial=stance is Stance.CLOSES and bool(_PARTIAL.search(sentence)),
                    numbers=tuple(numbers),
                )
            )
    return found


def _one(values: list[str], name: str, doc_id: str, issues: list[ExtractionIssue]) -> str | None:
    distinct = list(dict.fromkeys(values))
    if len(distinct) > 1:
        issues.append(
            ExtractionIssue(
                doc_id=doc_id, field=name, reason="conflicting", detail=", ".join(distinct)
            )
        )
        return None
    return distinct[0] if distinct else None


def _reference(
    texts: Sequence[str], doc_id: str, issues: list[ExtractionIssue]
) -> tuple[str | None, str | None]:
    """The submittal number and revision the first text that names them names."""
    for text in texts:
        numbers = [
            " ".join(m.group("number").rstrip(",.;:").split())
            for m in _SUBMITTAL_LABELLED.finditer(text)
        ] or [" ".join(m.group("number").split()) for m in _SUBMITTAL_CSI.finditer(text)]
        revisions = [normalize_revision(m.group("revision")) for m in _REVISION.finditer(text)]
        if numbers or revisions:
            return (
                _one(numbers, "note_closure.submittal_number", doc_id, issues),
                _one(revisions, "note_closure.revision", doc_id, issues),
            )
    return None, None


@dataclass(frozen=True, slots=True)
class _SignOff:
    name: str
    name_at: int
    role: Role | None
    role_text: str | None
    role_at: int | None


def _sign_off(text: str, start: int, end: int) -> _SignOff | None:
    """The name (and the role under it) after a valediction such as ``Regards,``."""
    lines: list[tuple[int, str]] = []
    position = start
    for raw in text[start:end].split("\n"):
        stripped = raw.strip()
        if stripped:
            lines.append((position + raw.index(stripped), stripped))
        position += len(raw) + 1
    for index, (_, line) in enumerate(lines):
        if not _VALEDICTION.match(line) or index + 1 >= len(lines):
            continue
        name_at, name = lines[index + 1]
        if len(name.split()) > 5 or any(ch.isdigit() for ch in name):
            return None
        role_at, role_text = lines[index + 2] if index + 2 < len(lines) else (None, None)
        role = role_of(role_text) if role_text else None
        return _SignOff(
            name=name,
            name_at=name_at,
            role=role,
            role_text=role_text if role else None,
            role_at=role_at if role else None,
        )
    return None


def _same_person(a: str, b: str) -> bool:
    return normalize_label(a) == normalize_label(b)


# --- Emails --------------------------------------------------------------------------


class _EmailGrounds:
    """Grounding for one message: headers by name and the body by its new spans."""

    def __init__(self, message: MailMessage, report: GroundingReport) -> None:
        self.message = message
        self.report = report
        self.issues: list[ExtractionIssue] = []

    def _kept[T](self, result: Grounded[T] | ExtractionIssue) -> Grounded[T] | None:
        if isinstance(result, ExtractionIssue):
            self.issues.append(result)
            return None
        return result

    def header[T](self, value: T, printed: str, header: str, name: str) -> Grounded[T] | None:
        source = self.message.headers.get(header, "")
        return self._kept(
            ground_text(
                value,
                printed,
                source,
                doc_id=self.message.doc_id,
                sha256=self.message.sha256,
                locator=f"header:{header}",
                name=name,
                report=self.report,
            )
        )

    def body[T](self, value: T, start: int, end: int, name: str) -> Grounded[T] | None:
        """``value`` cited by the body text between ``start`` and ``end``, which must lie
        inside one new span."""
        body = self.message.body
        span = next(((a, b) for a, b in body.new_spans if a <= start and end <= b), None)
        if span is None:
            self.issues.append(
                ExtractionIssue(
                    doc_id=self.message.doc_id,
                    field=name,
                    reason="quoted_text",
                    detail="the text is not in the message's own new text",
                )
            )
            return None
        return self._kept(
            ground_text(
                value,
                body.text[start:end],
                body.text[span[0] : span[1]],
                doc_id=self.message.doc_id,
                sha256=self.message.sha256,
                locator="body",
                name=name,
                report=self.report,
            )
        )


def closures_from_message(message: MailMessage) -> NoteClosuresExtraction:
    """Note responses in one parsed email."""
    report = GroundingReport()
    grounds = _EmailGrounds(message, report)
    body = message.body
    subject_numbers = note_numbers(message.subject or "")
    found = statements(body.text, body.new_spans, subject_numbers)
    result = NoteClosuresExtraction(report=report)
    if not found:
        return result
    doc_id = message.doc_id
    new_text = [body.text[a:b] for a, b in body.new_spans]
    sign_off = next(
        (s for a, b in body.new_spans if (s := _sign_off(body.text, a, b)) is not None), None
    )

    closed_by: Grounded[str] | None = None
    sender = message.sender
    if sender is not None and sender.name:
        closed_by = grounds.header(sender.name, sender.name, "from", "note_closure.closed_by")
    elif sign_off is not None:
        closed_by = grounds.body(
            sign_off.name,
            sign_off.name_at,
            sign_off.name_at + len(sign_off.name),
            "note_closure.closed_by",
        )
    else:
        grounds.issues.append(
            ExtractionIssue(doc_id=doc_id, field="note_closure.closed_by", reason="missing")
        )

    closer_role: Grounded[Role] | None = None
    if (
        closed_by is not None
        and sign_off is not None
        and sign_off.role is not None
        and sign_off.role_text is not None
        and sign_off.role_at is not None
        and _same_person(sign_off.name, closed_by.value)
    ):
        closer_role = grounds.body(
            sign_off.role,
            sign_off.role_at,
            sign_off.role_at + len(sign_off.role_text),
            "note_closure.closer_role",
        )

    closed_at: Grounded[datetime] | None = None
    if message.sent is not None and "date" in message.headers:
        printed = message.headers["date"]
        closed_at = grounds.header(message.sent, printed, "date", "note_closure.closed_at")
    else:
        grounds.issues.append(
            ExtractionIssue(
                doc_id=doc_id,
                field="note_closure.closed_at",
                reason="missing",
                detail="the message has no readable send time with a time zone",
            )
        )

    issues = grounds.issues
    for statement in _merged(found):
        if not statement.numbers:
            issues.append(
                ExtractionIssue(
                    doc_id=doc_id,
                    field="note_closure.note_numbers",
                    reason="missing",
                    detail="a response does not say which review note it answers",
                )
            )
            continue
        submittal, revision = _reference(
            [statement.text, *new_text, message.subject or ""], doc_id, issues
        )
        quote = grounds.body(
            statement.text, statement.start, statement.end, "note_closure.statement"
        )
        if quote is None:
            continue
        result.closures.append(
            NoteClosure(
                doc_id=doc_id,
                submittal_number=submittal,
                revision=revision,
                note_numbers=list(statement.numbers),
                closes=_closes(statement.stance),
                closed_by=closed_by,
                closer_role=closer_role,
                closed_at=closed_at,
                full_coverage=_coverage(statement),
                source=ClosureSource.EMAIL,
                statement=quote,
            )
        )
    result.issues = issues
    return result


def _merged(found: Sequence[Statement]) -> list[Statement]:
    """One statement per stance, coverage and set of notes: a second sentence that says
    the same thing about the same notes adds nothing."""
    kept: dict[tuple[Stance, bool, tuple[str, ...]], Statement] = {}
    for statement in found:
        kept.setdefault((statement.stance, statement.partial, statement.numbers), statement)
    return list(kept.values())


def _closes(stance: Stance) -> bool | None:
    return {Stance.CLOSES: True, Stance.KEEPS_OPEN: False}.get(stance)


def _coverage(statement: Statement) -> bool | None:
    if statement.stance is not Stance.CLOSES:
        return None
    return not statement.partial


# --- Letters (PDF) -------------------------------------------------------------------


def closures_from_pages(
    pages: Sequence[Page],
    *,
    doc_id: str,
    sha256: str,
    source: ClosureSource = ClosureSource.OTHER,
) -> NoteClosuresExtraction:
    """Note responses in a letter or RFI answer with a text layer."""
    report = GroundingReport()
    result = NoteClosuresExtraction(report=report)
    text = "\n".join(page.text() for page in pages)
    found = statements(text, [(0, len(text))])
    if not found:
        return result
    source_pages = SourcePages(doc_id, sha256, pages)
    issues: list[ExtractionIssue] = []

    def keep[T](value: T, printed: str, name: str) -> Grounded[T] | None:
        kept = ground(value, printed, source_pages, name, report=report)
        if isinstance(kept, ExtractionIssue):
            issues.append(kept)
            return None
        return kept

    sign_off = _sign_off(text, 0, len(text))
    closed_by = keep(sign_off.name, sign_off.name, "note_closure.closed_by") if sign_off else None
    if closed_by is None:
        issues.append(
            ExtractionIssue(doc_id=doc_id, field="note_closure.closed_by", reason="missing")
        )
    closer_role = (
        keep(sign_off.role, sign_off.role_text, "note_closure.closer_role")
        if sign_off is not None and sign_off.role is not None and sign_off.role_text
        else None
    )
    dates = [
        (printed, value)
        for line in text.splitlines()
        if (match := _DATE_LINE.match(line.strip())) is not None
        for printed, value in find_dates(match.group("text"))
        if isinstance(value, date)
    ]
    closure_date: Grounded[date] | None = None
    if len({value for _, value in dates}) == 1:
        closure_date = keep(dates[0][1], dates[0][0], "note_closure.closure_date")
    else:
        issues.append(
            ExtractionIssue(
                doc_id=doc_id,
                field="note_closure.closure_date",
                reason="conflicting" if dates else "missing",
            )
        )
    for statement in _merged(found):
        if not statement.numbers:
            issues.append(
                ExtractionIssue(
                    doc_id=doc_id,
                    field="note_closure.note_numbers",
                    reason="missing",
                    detail="a response does not say which review note it answers",
                )
            )
            continue
        submittal, revision = _reference([statement.text, text], doc_id, issues)
        quote = keep(statement.text, statement.text, "note_closure.statement")
        if quote is None:
            continue
        result.closures.append(
            NoteClosure(
                doc_id=doc_id,
                submittal_number=submittal,
                revision=revision,
                note_numbers=list(statement.numbers),
                closes=_closes(statement.stance),
                closed_by=closed_by,
                closer_role=closer_role,
                closure_date=closure_date,
                full_coverage=_coverage(statement),
                source=source,
                statement=quote,
            )
        )
    result.issues = issues
    return result


# --- Entry point ---------------------------------------------------------------------

_EMAIL_SUFFIXES = frozenset({".eml", ".msg"})


def is_email(data: bytes, file_name: str | None) -> bool:
    """An ``.eml``/``.msg`` file by name, or, without a telling name, bytes that start
    like an Outlook item or carry a ``From:`` header line."""
    if file_name and PurePath(file_name).suffix.lower() in _EMAIL_SUFFIXES:
        return True
    if file_name and PurePath(file_name).suffix:
        return False
    head = data[:4000].lower()
    return data.startswith(OLE_MAGIC) or head.startswith(b"from:") or b"\nfrom:" in head


def read_note_closures(
    data: bytes,
    *,
    doc_id: str,
    sha256: str,
    file_name: str | None = None,
    source: ClosureSource = ClosureSource.OTHER,
) -> NoteClosuresExtraction:
    """Note responses in an email (``.eml``/``.msg``) or a PDF letter. ``source`` labels a
    PDF's responses (for example ``rfi``); an email's are always ``email``."""
    if is_email(data, file_name):
        try:
            message = parse_mail(data, file_name=file_name, doc_id=doc_id)
        except MailError as error:
            return NoteClosuresExtraction(
                issues=[
                    ExtractionIssue(
                        doc_id=doc_id, field="note_closure", reason="unreadable", detail=str(error)
                    )
                ]
            )
        if message.sha256 != sha256:
            message = message.model_copy(update={"sha256": sha256})
        return closures_from_message(message)
    try:
        pages = read_pdf(data)
    except ValueError:
        pages = []
    if not any(page.words for page in pages):
        return NoteClosuresExtraction(
            issues=[
                ExtractionIssue(
                    doc_id=doc_id,
                    field="note_closure",
                    reason="unreadable",
                    detail="no readable text; the response needs OCR or a person",
                )
            ]
        )
    return closures_from_pages(pages, doc_id=doc_id, sha256=sha256, source=source)


__all__ = [
    "ROLE_WORDS",
    "NoteClosuresExtraction",
    "Stance",
    "Statement",
    "closures_from_message",
    "closures_from_pages",
    "is_email",
    "note_numbers",
    "read_note_closures",
    "role_of",
    "statements",
]
