"""Written approvals: an email that approves a named revision reads as an email stamp."""

from __future__ import annotations

import hashlib
from datetime import date
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

import pytest

from releasegate_core.enums import Disposition, ExtractionMethod, Role
from releasegate_docai.extract.prose import sentence_spans
from releasegate_docai.extract.written_approval import (
    WrittenApprovalExtraction,
    read_written_approval,
)

from .conftest import DATA, text_pdf

OWNER_EMAILS = sorted(DATA.glob("GAMMA/*/*owner-approval*.eml"))


def _read(data: bytes, name: str = "approval.eml") -> WrittenApprovalExtraction:
    return read_written_approval(
        data, doc_id="doc_apr", sha256=hashlib.sha256(data).hexdigest(), file_name=name
    )


def _email(body: str) -> bytes:
    message = EmailMessage(policy=SMTP)
    message["Message-ID"] = "<apr-1@owner.example>"
    message["Date"] = "Tue, 30 Jun 2026 10:15:00 +0100"
    message["From"] = "Mira Thornquist <m.thornquist@owner.example>"
    message["To"] = "Contractor <pm@contractor.example>"
    message["Subject"] = "SWGR-G1 owner approval"
    message.set_content(body + "\n\nRegards,\nMira Thornquist\nOwner's Representative\n")
    return message.as_bytes()


@pytest.mark.parametrize("path", OWNER_EMAILS, ids=[p.name for p in OWNER_EMAILS])
def test_every_owner_approval_reads_as_a_cited_email_stamp(path: Path) -> None:
    (stamp,) = _read(path.read_bytes(), path.name).approvals
    assert stamp.method is ExtractionMethod.EMAIL
    assert stamp.disposition is not None
    assert stamp.disposition.value is Disposition.APPROVED
    assert stamp.applies_to_revision is not None
    assert stamp.applies_to_revision.value == "A"
    assert stamp.submittal_number is not None
    assert stamp.submittal_number.value.endswith("-030") or stamp.submittal_number.value.endswith(
        "-031"
    )
    assert stamp.reviewer_role is not None
    assert stamp.reviewer_role.value is Role.OWNER_REPRESENTATIVE
    assert stamp.reviewer_name is not None
    assert stamp.reviewer_name.evidence.locator == "header:from"
    assert stamp.stamp_date is not None
    assert stamp.stamp_date.evidence.locator == "header:date"


def test_the_swgr_g1_approval_in_detail() -> None:
    (stamp,) = _read((DATA / "GAMMA/SWGR-G1/swgr-g1-owner-approval-1.eml").read_bytes()).approvals
    assert stamp.submittal_number is not None
    assert stamp.submittal_number.value == "26 23 00-031"
    assert stamp.disposition is not None
    assert stamp.disposition.evidence.quote == "approves"
    assert stamp.stamp_date is not None
    assert stamp.stamp_date.value == date(2026, 6, 30)


@pytest.mark.parametrize(
    "body",
    [
        "The Owner cannot approve 26 23 00-031 Rev A until the notes are closed.",
        "Approval of 26 23 00-031 Rev A will follow next week.",
        "Could you confirm the Owner approves 26 23 00-031 Rev A?",
        "The Owner approves 26 23 00-031 Rev A once the bus rating is corrected.",
        "For the record, we returned 26 23 00-031 Rev A marked approved on July 29, 2026.",
        "The Owner rejects 26 23 00-031 Rev A; approval is withheld.",
        "The Owner approves the revised layout.",  # names no revision
    ],
)
def test_nothing_short_of_an_approval_of_a_named_revision_counts(body: str) -> None:
    assert _read(_email(body)).approvals == []


def test_a_letter_is_read_like_an_email() -> None:
    data = text_pdf(["The Owner has reviewed submittal 26 23 00-031 Rev A and approves it."])
    (stamp,) = _read(data, "approval.pdf").approvals
    assert stamp.disposition is not None
    assert stamp.disposition.evidence.page == 1
    assert stamp.stamp_date is None  # a letter's date is not read here


def test_a_stop_after_a_bracket_ends_a_sentence() -> None:
    text = "Please record the approval of 26 33 53-030 Rev A (UPS-G1). The Owner has no comments."
    assert [text[a:b] for a, b in sentence_spans(text)] == [
        "Please record the approval of 26 33 53-030 Rev A (UPS-G1).",
        "The Owner has no comments.",
    ]
