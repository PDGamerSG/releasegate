"""Documents (content-addressed), their links to projects, and their pages."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from releasegate_core.db.base import Base, CreatedAtMixin, enum_column, utcnow
from releasegate_core.enums import DocType

ID = String(40)


class Document(CreatedAtMixin, Base):
    """One stored file. The id is derived from its sha256, so bytes are stored once."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    doc_type: Mapped[DocType] = mapped_column(
        enum_column(DocType, "doc_type"),
        nullable=False,
        default=DocType.UNKNOWN,
    )
    media_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_uri: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    """Where it came from: upload, connector name, email attachment, or synthetic."""
    synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    parent_document_id: Mapped[str | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    """Set for an email attachment, pointing at its email."""


class ProjectDocument(Base):
    """A document as uploaded to one project, under the name it was given there."""

    __tablename__ = "project_documents"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class DocumentPage(Base):
    __tablename__ = "document_pages"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    page_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    width: Mapped[float] = mapped_column(Float, nullable=False)
    height: Mapped[float] = mapped_column(Float, nullable=False)
    has_text_layer: Mapped[bool] = mapped_column(Boolean, nullable=False)
    ocr_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    text: Mapped[str | None] = mapped_column(Text)
