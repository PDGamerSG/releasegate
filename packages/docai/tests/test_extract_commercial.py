"""An executed purchase order that prints its total confirms the price, and nothing else does."""

from __future__ import annotations

from decimal import Decimal

import pytest

from releasegate_core.evidence import Evidence
from releasegate_core.records import Grounded, PoRevision
from releasegate_docai.extract.commercial import commercial_from_po

SHA = "a" * 64


def _cite(quote: str) -> Evidence:
    return Evidence(doc_id="doc_po", sha256=SHA, page=1, quote=quote)


def _po(*, executed: bool | None, total: Decimal | None, confidence: float = 1.0) -> PoRevision:
    return PoRevision(
        doc_id="doc_po",
        po_number=Grounded[str](value="PO-1", evidence=_cite("PO-1")),
        revision=Grounded[str](value="1", evidence=_cite("Rev 1")),
        executed=Grounded[bool](
            value=executed, evidence=_cite("Accepted by supplier"), confidence=confidence
        )
        if executed is not None
        else None,
        total_value=Grounded[Decimal](value=total, evidence=_cite("USD 1,268,500.00"), unit="USD")
        if total is not None
        else None,
    )


def test_an_executed_order_with_a_total_confirms_the_price_citing_the_total() -> None:
    status = commercial_from_po(_po(executed=True, total=Decimal("1268500.00"), confidence=0.9))
    assert status is not None
    assert status.price_confirmed is not None
    assert status.price_confirmed.value is True
    assert status.price_confirmed.evidence.quote == "USD 1,268,500.00"
    assert status.price_confirmed.confidence == 0.9
    assert status.deposit_paid is None


@pytest.mark.parametrize(
    ("executed", "total"),
    [(False, Decimal(100)), (None, Decimal(100)), (True, None), (True, Decimal(0))],
)
def test_anything_less_confirms_nothing(executed: bool | None, total: Decimal | None) -> None:
    assert commercial_from_po(_po(executed=executed, total=total)) is None


def test_legacy_bare_signature_cannot_confirm_price() -> None:
    record = _po(executed=True, total=Decimal(100))
    record = record.model_copy(
        update={"executed": Grounded[bool](value=True, evidence=_cite("/s/ Synthetic Buyer"))}
    )
    assert commercial_from_po(record) is None
