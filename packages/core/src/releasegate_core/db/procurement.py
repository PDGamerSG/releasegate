"""Purchase orders and submittals: the two sides of the configuration comparison."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from releasegate_core.db.base import Base, enum_column
from releasegate_core.db.facts import FactMixin, JSONDocument
from releasegate_core.enums import Disposition, ExtractionMethod, Role


class PurchaseOrder(FactMixin, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (UniqueConstraint("project_id", "po_number"),)

    package_id: Mapped[str | None] = mapped_column(
        ForeignKey("packages.id", ondelete="SET NULL"), index=True
    )
    po_number: Mapped[str] = mapped_column(String(80), nullable=False)
    supplier_name: Mapped[str | None] = mapped_column(String(200))


class PORevision(FactMixin, Base):
    __tablename__ = "po_revisions"

    purchase_order_id: Mapped[str] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    revision: Mapped[str] = mapped_column(String(20), nullable=False)
    revision_date: Mapped[date | None] = mapped_column(Date)
    executed: Mapped[bool | None] = mapped_column(Boolean)
    """None when the document does not show whether the revision was signed."""
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    """active, on_hold or cancelled."""
    supersedes_revision: Mapped[str | None] = mapped_column(String(20))
    change_summary: Mapped[str | None] = mapped_column(Text)


class POLine(FactMixin, Base):
    __tablename__ = "po_lines"

    po_revision_id: Mapped[str] = mapped_column(
        ForeignKey("po_revisions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[str | None] = mapped_column(String(40))
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONDocument, nullable=False, default=dict)
    """Catalog attribute key to cited value: {value, unit, evidence}."""


class Submittal(FactMixin, Base):
    __tablename__ = "submittals"
    __table_args__ = (UniqueConstraint("project_id", "submittal_number"),)

    package_id: Mapped[str | None] = mapped_column(
        ForeignKey("packages.id", ondelete="SET NULL"), index=True
    )
    submittal_number: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    spec_section: Mapped[str | None] = mapped_column(String(40))


class SubmittalRevision(FactMixin, Base):
    __tablename__ = "submittal_revisions"

    submittal_id: Mapped[str] = mapped_column(
        ForeignKey("submittals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    revision: Mapped[str] = mapped_column(String(20), nullable=False)
    revision_date: Mapped[date | None] = mapped_column(Date)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONDocument, nullable=False, default=dict)


class Transmittal(FactMixin, Base):
    __tablename__ = "transmittals"

    submittal_id: Mapped[str | None] = mapped_column(
        ForeignKey("submittals.id", ondelete="SET NULL"), index=True
    )
    transmittal_number: Mapped[str | None] = mapped_column(String(80))
    transmittal_date: Mapped[date | None] = mapped_column(Date)


class Stamp(FactMixin, Base):
    __tablename__ = "stamps"

    transmittal_id: Mapped[str | None] = mapped_column(
        ForeignKey("transmittals.id", ondelete="SET NULL"), index=True
    )
    disposition: Mapped[Disposition | None] = mapped_column(enum_column(Disposition, "disposition"))
    """None when no disposition is ticked or the stamp is unreadable."""
    reviewer_name: Mapped[str | None] = mapped_column(String(200))
    reviewer_role: Mapped[Role | None] = mapped_column(enum_column(Role, "reviewer_role"))
    stamp_date: Mapped[date | None] = mapped_column(Date)
    applies_to_revision: Mapped[str | None] = mapped_column(String(20))
    readability: Mapped[str] = mapped_column(String(20), nullable=False, default="clear")
    """clear, degraded or unreadable."""
    method: Mapped[ExtractionMethod] = mapped_column(
        enum_column(ExtractionMethod, "stamp_method"), nullable=False
    )


class ReviewNote(FactMixin, Base):
    __tablename__ = "review_notes"

    submittal_revision_id: Mapped[str | None] = mapped_column(
        ForeignKey("submittal_revisions.id", ondelete="SET NULL"), index=True
    )
    note_number: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String(40))
    blocking: Mapped[bool] = mapped_column(Boolean, nullable=False)
    classification_basis: Mapped[str] = mapped_column(Text, nullable=False)
    """The policy rule that decided blocking, for example notes.categories.blocking."""


class NoteClosure(FactMixin, Base):
    __tablename__ = "note_closures"

    review_note_id: Mapped[str] = mapped_column(
        ForeignKey("review_notes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    closed_by: Mapped[str | None] = mapped_column(String(200))
    closer_role: Mapped[Role | None] = mapped_column(enum_column(Role, "closer_role"))
    closure_date: Mapped[date | None] = mapped_column(Date)
    full_coverage: Mapped[bool | None] = mapped_column(Boolean)
    """None when it is unclear whether the closure covers the whole note."""


__all__ = [
    "NoteClosure",
    "POLine",
    "PORevision",
    "PurchaseOrder",
    "ReviewNote",
    "Stamp",
    "Submittal",
    "SubmittalRevision",
    "Transmittal",
]
