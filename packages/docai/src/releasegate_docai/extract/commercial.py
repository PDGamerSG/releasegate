"""Commercial status from an executed purchase order (input to R8).

A purchase order signed by both parties that prints its total order value is the
written agreement on price, so it confirms the price. The confirmation cites the printed
total, and its reading confidence is the lower of the total's and the signature block's.

An order that is not executed, whose signature block could not be read, or that prints
no total confirms nothing: no status is returned, never ``price_confirmed=False``, since
the absence of a signature says nothing about the price. A purchase order never shows a
deposit as paid; that takes a payment record.
"""

from __future__ import annotations

from releasegate_core.records import CommercialStatus, Grounded, PoRevision


def commercial_from_po(record: PoRevision) -> CommercialStatus | None:
    """The price confirmation an executed purchase order gives, or ``None``."""
    executed, total = record.executed, record.total_value
    if executed is None or not executed.value or total is None or total.value <= 0:
        return None
    confirmed = Grounded[bool](
        value=True,
        evidence=total.evidence,
        confidence=min(total.confidence, executed.confidence),
    )
    return CommercialStatus(doc_id=record.doc_id, price_confirmed=confirmed)


__all__ = ["commercial_from_po"]
