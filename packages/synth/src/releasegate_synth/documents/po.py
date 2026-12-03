"""Synthetic purchase orders: one model, several page layouts.

A :class:`PurchaseOrder` is one revision of one PO. It carries the release-critical
attributes as printed (catalog key plus wording), the revision history, the execution
status and the signature. Layouts differ the way real buyers' forms differ: labels,
fonts, date formats, how revisions are named and where the attributes sit.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import PackageType
from releasegate_synth.registry import SyntheticOrganization, SyntheticPerson


class POStatus(StrEnum):
    EXECUTED = "executed"
    """Signed by the buyer. Only executed revisions supersede earlier ones."""
    UNSIGNED = "unsigned"
    """Issued for review but never signed."""
    ON_HOLD = "on_hold"
    """Signed, then put on hold."""
    CANCELLED = "cancelled"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AttributeValue(_Model):
    """One configuration attribute as it appears on a document."""

    key: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    value: Annotated[str, Field(min_length=1)]
    label: str | None = None
    """Printed label. ``None`` lets the layout choose one from the catalog."""


class POLine(_Model):
    line: Annotated[int, Field(ge=1)]
    description: Annotated[str, Field(min_length=1)]
    quantity: Annotated[Decimal, Field(gt=0)]
    unit: str = "EA"
    unit_price: Annotated[Decimal, Field(ge=0)]

    @property
    def extended(self) -> Decimal:
        return self.quantity * self.unit_price


class RevisionEntry(_Model):
    revision: Annotated[int, Field(ge=0)]
    issued: date
    description: Annotated[str, Field(min_length=1)]
    status: POStatus


DEFAULT_TERMS: tuple[str, ...] = (
    "Seller shall not release equipment to manufacture until shop drawings are approved "
    "in writing by the Buyer.",
    "Any deviation from this order or the contract documents must be disclosed in writing "
    "with the submittal.",
    "This order is governed by the prime contract, which takes precedence over this order "
    "where they conflict.",
)


class PurchaseOrder(_Model):
    """One revision of one purchase order."""

    synthetic: Literal[True] = True
    po_number: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$")]
    revision: Annotated[int, Field(ge=0)]
    issued: date
    project_code: str
    project_name: str
    site: str
    buyer_org: SyntheticOrganization
    buyer: SyntheticPerson
    vendor: SyntheticOrganization
    vendor_contact: SyntheticPerson
    package_tag: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$")]
    package_type: PackageType
    package_title: str
    ofci: bool = False
    """Owner-furnished, contractor-installed: the owner buys the equipment."""
    lines: Annotated[list[POLine], Field(min_length=1)]
    attributes: Annotated[list[AttributeValue], Field(min_length=1)]
    status: POStatus
    change_summary: list[str] = Field(default_factory=list[str])
    """What this revision changed, in the buyer's words."""
    history: Annotated[list[RevisionEntry], Field(min_length=1)]
    """Every revision up to and including this one, oldest first."""
    signed_by: SyntheticPerson | None = None
    signed_on: date | None = None
    status_reason: str | None = None
    """Why the order is on hold or cancelled."""
    required_on_site: date | None = None
    terms: tuple[str, ...] = DEFAULT_TERMS
    currency: Literal["USD", "EUR", "INR"] = "USD"

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        signed = self.signed_by is not None and self.signed_on is not None
        if (self.signed_by is None) != (self.signed_on is None):
            raise ValueError("signed_by and signed_on go together")
        if self.status is POStatus.UNSIGNED and signed:
            raise ValueError("an unsigned revision cannot carry a signature")
        if self.status is not POStatus.UNSIGNED and not signed:
            raise ValueError(f"a {self.status.value} revision needs a signature")
        if (self.status in {POStatus.ON_HOLD, POStatus.CANCELLED}) != (
            self.status_reason is not None
        ):
            raise ValueError("status_reason is required exactly for holds and cancellations")
        last = self.history[-1]
        if (last.revision, last.issued, last.status) != (self.revision, self.issued, self.status):
            raise ValueError("the last history entry must describe this revision")
        revisions = [entry.revision for entry in self.history]
        if revisions != sorted(set(revisions)):
            raise ValueError("history revisions must increase")
        keys = [a.key for a in self.attributes]
        if len(set(keys)) != len(keys):
            raise ValueError("an attribute appears twice")
        if self.package_type is not PackageType.OTHER:
            known = set(load_catalog(self.package_type).keys())
            unknown = sorted(set(keys) - known)
            if unknown:
                raise ValueError(f"not in the {self.package_type.value} catalog: {unknown}")
        lines = [line.line for line in self.lines]
        if len(set(lines)) != len(lines):
            raise ValueError("duplicate line numbers")
        return self

    @property
    def total(self) -> Decimal:
        return sum((line.extended for line in self.lines), Decimal(0))

    def attribute(self, key: str) -> AttributeValue:
        for attribute in self.attributes:
            if attribute.key == key:
                return attribute
        raise KeyError(key)

    def label_for(self, attribute: AttributeValue) -> str:
        if attribute.label is not None:
            return attribute.label
        if self.package_type is PackageType.OTHER:
            return attribute.key.replace("_", " ").capitalize()
        return load_catalog(self.package_type).get(attribute.key).label


class POLayout(StrEnum):
    A = "a"
    """Contractor form: sans-serif, boxed header, ruled tables, ISO dates, "Rev 2"."""
    B = "b"
    """Legal-style amendment: serif, "Amendment No. 02", long dates, Schedule A data."""
