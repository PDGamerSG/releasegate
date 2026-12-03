"""Columns shared by every fact table.

Facts are append-only: a correction is a new row, never an update. Each fact names the
document it came from and carries its evidence (the cited regions and quotes) as JSONB.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column
from sqlalchemy.types import JSON

from releasegate_core.db.base import utcnow

ID = String(40)
JSONDocument = JSON().with_variant(JSONB(), "postgresql")
"""JSONB on Postgres, plain JSON elsewhere (used by in-memory tests)."""


class FactMixin:
    id: Mapped[str] = mapped_column(ID, primary_key=True)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONDocument, nullable=False, default=list
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    @declared_attr
    @classmethod
    def project_id(cls) -> Mapped[str]:
        return mapped_column(
            ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
        )

    @declared_attr
    @classmethod
    def document_id(cls) -> Mapped[str | None]:
        return mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), index=True)
