"""Generate a series of purchase order revisions from an original and a list of changes.

Real PO histories are messy: some revisions are issued but never signed, orders are put on
hold and released again, and some are cancelled. Each :class:`RevisionChange` describes
one such step; :func:`revision_series` applies them in order, keeps the revision history,
and writes the "changes in this revision" lines the way a buyer would.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import PackageType
from releasegate_synth.documents.po import (
    AttributeValue,
    POLayout,
    POLine,
    POStatus,
    PurchaseOrder,
    RevisionEntry,
)
from releasegate_synth.documents.po_render import render_po
from releasegate_synth.registry import SyntheticPerson


class RevisionChange(BaseModel):
    """One step in a PO's history."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    issued: date
    description: Annotated[str, Field(min_length=1)]
    """Short entry for the revision history table."""
    set_attributes: Mapping[str, str] = Field(default_factory=dict[str, str])
    """Attribute key to new printed value. New keys are added."""
    remove_attributes: frozenset[str] = frozenset()
    notes: tuple[str, ...] = ()
    """Extra lines for the change summary, such as commercial changes."""
    lines: tuple[POLine, ...] | None = None
    """Replacement line items, or ``None`` to keep the current ones."""
    status: POStatus = POStatus.EXECUTED
    signed_on: date | None = None
    """Defaults to the issue date for signed revisions."""
    status_reason: str | None = None
    required_on_site: date | None = None


class RevisionError(ValueError):
    """Raised when a change cannot follow the current revision."""


def _attribute_changes(
    order: PurchaseOrder, change: RevisionChange
) -> tuple[list[AttributeValue], list[str]]:
    current = {a.key: a for a in order.attributes}
    if order.package_type is not PackageType.OTHER:
        known = set(load_catalog(order.package_type).keys())
        unknown = sorted(set(change.set_attributes) - known)
        if unknown:
            raise RevisionError(f"not in the {order.package_type.value} catalog: {unknown}")
    missing = sorted(change.remove_attributes - current.keys())
    if missing:
        raise RevisionError(f"cannot remove attributes the order does not have: {missing}")
    summary: list[str] = []
    updated: list[AttributeValue] = []
    for attribute in order.attributes:
        label = order.label_for(attribute)
        if attribute.key in change.remove_attributes:
            summary.append(f"{label} deleted (was {attribute.value}).")
            continue
        new_value = change.set_attributes.get(attribute.key)
        if new_value is not None and new_value != attribute.value:
            summary.append(f"{label} changed from {attribute.value} to {new_value}.")
            updated.append(attribute.model_copy(update={"value": new_value}))
        else:
            updated.append(attribute)
    for key, value in change.set_attributes.items():
        if key not in current:
            added = AttributeValue(key=key, value=value)
            updated.append(added)
            summary.append(f"{order.label_for(added)} added: {value}.")
    return updated, summary


def revise(
    order: PurchaseOrder, change: RevisionChange, signer: SyntheticPerson | None = None
) -> PurchaseOrder:
    """The next revision of ``order`` after applying ``change``."""
    if order.status is POStatus.CANCELLED:
        raise RevisionError(f"{order.po_number} is cancelled and cannot be revised")
    if change.issued < order.issued:
        raise RevisionError("a revision cannot be issued before the previous one")
    attributes, summary = _attribute_changes(order, change)
    summary.extend(change.notes)
    revision = order.revision + 1
    signed = change.status is not POStatus.UNSIGNED
    signatory = signer or order.signed_by or order.buyer
    entry = RevisionEntry(
        revision=revision,
        issued=change.issued,
        description=change.description,
        status=change.status,
    )
    return PurchaseOrder.model_validate(
        {
            **order.model_dump(exclude={"signed_by", "signed_on", "status_reason"}),
            "revision": revision,
            "issued": change.issued,
            "attributes": attributes,
            "lines": list(change.lines) if change.lines is not None else order.lines,
            "status": change.status,
            "change_summary": summary or [change.description],
            "history": [*order.history, entry],
            "signed_by": signatory if signed else None,
            "signed_on": (change.signed_on or change.issued) if signed else None,
            "status_reason": change.status_reason,
            "required_on_site": change.required_on_site or order.required_on_site,
        }
    )


def revision_series(
    original: PurchaseOrder,
    changes: Sequence[RevisionChange],
    signer: SyntheticPerson | None = None,
) -> list[PurchaseOrder]:
    """The original followed by one revision per change."""
    series = [original]
    for change in changes:
        series.append(revise(series[-1], change, signer))
    return series


def series_filename(order: PurchaseOrder) -> str:
    return f"{order.po_number}_rev{order.revision}.pdf"


def render_series(series: Sequence[PurchaseOrder], layout: POLayout) -> dict[str, bytes]:
    """File name to PDF bytes for every revision in the series."""
    return {series_filename(order): render_po(order, layout) for order in series}
