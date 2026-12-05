"""Deposit confirmations (SPEC §4.11, R8), from emails and letters.

A supplier confirms that the buyer's deposit against a purchase order has arrived::

    We confirm receipt of your deposit of USD 29,800.00, 10 percent of the order value,
    against PO-BETA-2001 on 3 June 2026.

    Thank you, the 15 percent deposit for PO-BETA-2004 (USD 135,750.00) has been received.

    Payment received. The 10 percent deposit on PO-BETA-2006 is confirmed.

Only a sentence that names a deposit, says it was received or confirmed, and names the
purchase order counts. A sentence that asks, requests, reminds or says the deposit is
still owed ("the deposit has not been received", "please arrange the deposit") is never a
confirmation. The order number is kept with the confirmation, and ingestion keeps only a
confirmation whose order is one of the package's own (:mod:`releasegate_docai.ingest`),
so a deposit for another order never satisfies R8. Each value is cited where it is
printed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from releasegate_core.records import CommercialStatus, ExtractionIssue, Grounded
from releasegate_docai.extract.prose import Hit, Prose, Sentence, pdf_pages
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.mail import parse_mail

_DEPOSIT = re.compile(r"\b(?:deposit|down[- ]payment|advance payment)\b", re.I)
_RECEIVED = re.compile(
    r"\b(?:receipt of|received|reached our account|credited|is confirmed|"
    r"has been confirmed|are confirmed|have been paid|has been paid|paid in full)\b",
    re.I,
)
_NOT_YET = re.compile(
    r"\b(?:not|no|never|awaiting|await|pending|outstanding|overdue|unpaid|yet to|due|"
    r"please|kindly|request|requested|remind|reminder|invoice|will|would|could|should|"
    r"once|when|if|until|before)\b",
    re.I,
)
_ORDER = re.compile(r"\b(?P<po>PO[-\s]?[A-Z0-9]+(?:-[A-Z0-9]+)*)\b")


@dataclass(slots=True)
class DepositConfirmation:
    """A confirmed deposit and the purchase order it was paid against."""

    po_number: Grounded[str]
    status: CommercialStatus


@dataclass(slots=True)
class DepositExtraction:
    confirmations: list[DepositConfirmation] = field(default_factory=list[DepositConfirmation])
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


def _confirming(sentence: Sentence) -> bool:
    text = sentence.text
    return (
        _DEPOSIT.search(text) is not None
        and _RECEIVED.search(text) is not None
        and _NOT_YET.search(text) is None
        and not text.rstrip().endswith("?")
    )


def _order(prose: Prose, sentence: Sentence) -> Hit | None:
    for match in _ORDER.finditer(sentence.text):
        shifted = re.compile(re.escape(match.group("po")))
        found = shifted.search(sentence.passage.text, sentence.start, sentence.end)
        if found is not None:
            return Hit(found, sentence.passage)
    return None


def extract_deposit(prose: Prose) -> DepositExtraction:
    """Read deposit confirmations from a letter's or an email's running text."""
    found: list[DepositConfirmation] = []
    seen: set[str] = set()
    for sentence in prose.sentences(prose.body):
        if not _confirming(sentence):
            continue
        order = _order(prose, sentence)
        if order is None:
            prose.issue("commercial.deposit_paid", "no_order", "the deposit names no order")
            continue
        printed = order.group()
        po = prose.keep_hit(printed, order, "commercial.po_number")
        quote = sentence.text.strip()
        paid = prose.keep(
            True,
            quote,
            sentence.passage,
            "commercial.deposit_paid",
            span=(sentence.start, sentence.end),
        )
        if po is None or paid is None or po.value in seen:
            continue
        seen.add(po.value)
        found.append(
            DepositConfirmation(
                po_number=po,
                status=CommercialStatus(doc_id=prose.doc_id, deposit_paid=paid),
            )
        )
    return DepositExtraction(confirmations=found, issues=prose.issues, report=prose.report)


def read_deposit(
    data: bytes, *, doc_id: str, sha256: str, file_name: str | None = None
) -> DepositExtraction:
    """Read deposit confirmations from an ``.eml``/``.msg`` email or a PDF letter."""
    name = (file_name or "").lower()
    if data.startswith(b"%PDF") or name.endswith(".pdf"):
        pages = pdf_pages(data, doc_id=doc_id, file_name=file_name)
        if isinstance(pages, ExtractionIssue):
            return DepositExtraction(issues=[pages])
        return extract_deposit(Prose.from_pages(pages, doc_id=doc_id, sha256=sha256))
    try:
        message = parse_mail(data, file_name=file_name, doc_id=doc_id)
    except ValueError as error:
        issue = ExtractionIssue(
            doc_id=doc_id, field="document", reason="unreadable", detail=str(error)
        )
        return DepositExtraction(issues=[issue])
    return extract_deposit(Prose.from_mail(message))


__all__ = ["DepositConfirmation", "DepositExtraction", "extract_deposit", "read_deposit"]
