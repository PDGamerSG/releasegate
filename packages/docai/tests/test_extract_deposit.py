"""Deposit confirmations: only a received deposit against a named order counts."""

from __future__ import annotations

import hashlib
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

import pytest

from releasegate_docai.extract.deposit import DepositExtraction, read_deposit

from .conftest import DATA, text_pdf

DEV_EMAILS = sorted(p for p in DATA.glob("*/*/*deposit*.eml") if p.parts[-3] != "ZETA")


def _read(data: bytes, name: str = "deposit.eml") -> DepositExtraction:
    return read_deposit(
        data, doc_id="doc_dep", sha256=hashlib.sha256(data).hexdigest(), file_name=name
    )


def _email(body: str) -> bytes:
    message = EmailMessage(policy=SMTP)
    message["Message-ID"] = "<dep-1@supplier.example>"
    message["Date"] = "Thu, 04 Jun 2026 08:40:00 -0700"
    message["From"] = "Elin Marchetti <e.marchetti@supplier.example>"
    message["To"] = "Tamsin Eskildsen <t.eskildsen@builder.example>"
    message["Subject"] = "PO-BETA-2001 deposit"
    message.set_content(body)
    return message.as_bytes()


@pytest.mark.parametrize("path", DEV_EMAILS, ids=[p.name for p in DEV_EMAILS])
def test_every_dev_confirmation_names_its_order_and_cites_the_sentence(path: Path) -> None:
    result = _read(path.read_bytes(), path.name)
    (confirmation,) = result.confirmations
    assert confirmation.po_number.value.startswith("PO-")
    assert confirmation.po_number.value in path.read_text().replace("=\n", "")
    paid = confirmation.status.deposit_paid
    assert paid is not None
    assert paid.value is True
    assert "deposit" in paid.evidence.quote.lower()
    assert paid.evidence.locator == "body"
    assert confirmation.status.price_confirmed is None


@pytest.mark.parametrize(
    "body",
    [
        "The 10 percent deposit on PO-BETA-2001 has not been received.",
        "Please arrange the deposit for PO-BETA-2001 so we can confirm the order.",
        "Has the deposit for PO-BETA-2001 been received?",
        "We are awaiting the deposit on PO-BETA-2001; it is confirmed once paid.",
        "Reminder: the deposit invoice for PO-BETA-2001 is overdue.",
        "The deposit for PO-BETA-2001 will be confirmed when received.",
        "Thank you for PO-BETA-2001. Our accounts team has received the order.",
    ],
)
def test_nothing_short_of_a_received_deposit_counts(body: str) -> None:
    assert _read(_email(body)).confirmations == []


def test_a_confirmation_that_names_no_order_is_an_issue() -> None:
    result = _read(_email("Payment received. Your deposit is confirmed."))
    assert result.confirmations == []
    assert ("commercial.deposit_paid", "no_order") in {(i.field, i.reason) for i in result.issues}


def test_a_letter_is_read_like_an_email() -> None:
    data = text_pdf(["We confirm receipt of your deposit of USD 29,800.00 against PO-BETA-2001."])
    (confirmation,) = _read(data, "receipt.pdf").confirmations
    assert confirmation.po_number.value == "PO-BETA-2001"
    paid = confirmation.status.deposit_paid
    assert paid is not None
    assert paid.evidence.page == 1
