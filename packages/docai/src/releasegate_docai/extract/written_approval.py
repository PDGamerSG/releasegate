"""Written approvals of a submittal revision (SPEC §4.6, R6), from emails and letters.

Some policies need a second approval besides the engineer's stamp, often the owner's,
and it usually arrives in writing::

    The Owner has reviewed submittal 26 23 00-031 Rev A for SWGR-G1 and approves it for
    fabrication.

    Owner approval: 26 32 13-030, revision A, is accepted on behalf of the Owner.

    Please record the Owner's approval of 26 33 53-030 Rev A (UPS-G1).

Such an approval is read as a stamp record with ``method = email``: the approving words
are its ``approved`` disposition, the submittal number and revision it names are the
revision it applies to, the sender (else the name under the sign-off) is the reviewer,
the role printed under that name is the reviewer's role, and the date it was sent is the
stamp date. R6 then checks the signer's authority on that date like any stamp.

Only a sentence that names an approval, a submittal number and a revision counts. A
question, or a sentence that withholds, conditions or defers the approval ("approval
will follow", "cannot approve", "approved once the notes are closed"), is never one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from releasegate_core.enums import Disposition, ExtractionMethod
from releasegate_core.records import ExtractionIssue, Grounded, Stamp
from releasegate_docai.extract.early_release import signed_by
from releasegate_docai.extract.po import normalize_revision
from releasegate_docai.extract.prose import Hit, Prose, Sentence, pdf_pages
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.mail import parse_mail

_APPROVES = re.compile(
    r"\b(?:approves?|(?:is|are|hereby) approved|approval(?: of|:)|is accepted|are accepted|"
    r"accepts?)\b",
    re.I,
)
"""An approval made by the sentence itself. A past report of a stamp ("we returned Rev A
marked approved") is not one: the stamp is the approval, read from the stamp."""
_WITHHELD = re.compile(
    r"\b(?:not|no|cannot|can't|unable|withh[eo]ld|withheld|reject(?:s|ed)?|pending|"
    r"awaiting|await|will|would|could|should|once|if|unless|until|subject to|"
    r"conditional|provided that|after|before|to follow|requests?|requested)\b",
    re.I,
)
_REFERENCE = re.compile(
    r"\b(?P<number>\d{2}\s\d{2}\s\d{2}-\d{3})\b,?\s*"
    r"(?:rev(?:ision)?\.?\s*(?P<revision>(?-i:[A-Z]{1,2}\d{0,2}|\d{1,3}))\b)",
    re.I,
)


@dataclass(slots=True)
class WrittenApprovalExtraction:
    approvals: list[Stamp] = field(default_factory=list[Stamp])
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


def _approving(sentence: Sentence) -> re.Match[str] | None:
    text = sentence.text
    if text.rstrip().endswith("?") or _WITHHELD.search(text) is not None:
        return None
    return _APPROVES.search(text)


def _in_passage(sentence: Sentence, match: re.Match[str]) -> Hit:
    """``match`` (found in the sentence's text) as a hit in the whole passage."""
    pattern = re.compile(re.escape(match.group(0)))
    found = pattern.search(sentence.passage.text, sentence.start, sentence.end)
    assert found is not None  # the sentence is a slice of the passage
    return Hit(found, sentence.passage)


def extract_written_approval(prose: Prose) -> WrittenApprovalExtraction:
    """Read the approvals a letter's or an email's running text states."""
    found: list[Stamp] = []
    for sentence in prose.sentences(prose.body):
        approves = _approving(sentence)
        reference = _REFERENCE.search(sentence.text) if approves else None
        if approves is None or reference is None:
            continue
        number_hit = _in_passage(sentence, reference)
        number = prose.keep(
            " ".join(reference["number"].split()),
            reference["number"],
            sentence.passage,
            "stamp.submittal_number",
            span=number_hit.span(),
        )
        revision = prose.keep(
            normalize_revision(reference["revision"]),
            reference["revision"],
            sentence.passage,
            "stamp.applies_to_revision",
            span=number_hit.span(),
        )
        verb = _in_passage(sentence, approves)
        disposition = prose.keep_hit(Disposition.APPROVED, verb, "stamp.disposition")
        if number is None or revision is None or disposition is None:
            continue
        signer, role = signed_by(prose)
        sent = prose.sent("stamp.stamp_date") if prose.message is not None else None
        day = (
            Grounded[date](value=sent.value.date(), evidence=sent.evidence)
            if sent is not None
            else None
        )
        found.append(
            Stamp(
                doc_id=prose.doc_id,
                submittal_number=number,
                applies_to_revision=revision,
                disposition=disposition,
                reviewer_name=signer,
                reviewer_role=role,
                stamp_date=day,
                method=ExtractionMethod.EMAIL,
            )
        )
        break  # one approval per document; a repeat names the same revision
    return WrittenApprovalExtraction(approvals=found, issues=prose.issues, report=prose.report)


def read_written_approval(
    data: bytes, *, doc_id: str, sha256: str, file_name: str | None = None
) -> WrittenApprovalExtraction:
    """Read a written approval from an ``.eml``/``.msg`` email or a PDF letter."""
    name = (file_name or "").lower()
    if data.startswith(b"%PDF") or name.endswith(".pdf"):
        pages = pdf_pages(data, doc_id=doc_id, file_name=file_name)
        if isinstance(pages, ExtractionIssue):
            return WrittenApprovalExtraction(issues=[pages])
        return extract_written_approval(Prose.from_pages(pages, doc_id=doc_id, sha256=sha256))
    try:
        message = parse_mail(data, file_name=file_name, doc_id=doc_id)
    except ValueError as error:
        issue = ExtractionIssue(
            doc_id=doc_id, field="document", reason="unreadable", detail=str(error)
        )
        return WrittenApprovalExtraction(issues=[issue])
    return extract_written_approval(Prose.from_mail(message))


__all__ = ["WrittenApprovalExtraction", "extract_written_approval", "read_written_approval"]
