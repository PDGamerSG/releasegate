"""Every value read from a document, with where it was found and how."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from releasegate_core.db.base import Base, enum_column, utcnow
from releasegate_core.db.facts import ID, JSONDocument
from releasegate_core.enums import ExtractionMethod


class Extraction(Base):
    """One extracted field. Rows that failed the grounding guard are kept with
    ``grounded = false`` so the drop is auditable, but rules never use them."""

    __tablename__ = "extractions"

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    record_type: Mapped[str] = mapped_column(String(40), nullable=False)
    """po_revision, po_line, stamp, review_note, quote and so on."""
    field: Mapped[str] = mapped_column(String(80), nullable=False)
    value: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(16))
    page: Mapped[int | None] = mapped_column(Integer)
    bbox: Mapped[list[float] | None] = mapped_column(JSONDocument)
    sheet: Mapped[str | None] = mapped_column(String(120))
    row: Mapped[int | None] = mapped_column(Integer)
    column: Mapped[str | None] = mapped_column(String(40))
    locator: Mapped[str | None] = mapped_column(String(120))
    quote: Mapped[str | None] = mapped_column(Text)
    method: Mapped[ExtractionMethod] = mapped_column(
        enum_column(ExtractionMethod, "extraction_method"), nullable=False
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    grounded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    prompt_id: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
