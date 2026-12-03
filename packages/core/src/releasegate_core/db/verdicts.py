"""Runs (one specialist call each) and versioned verdicts.

A verdict stores the canonical input snapshot it was computed from and that snapshot's
hash, so any decision can be replayed exactly (SPEC §9). New evidence never edits a
verdict: it produces a new version that names the one it supersedes.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from releasegate_core.db.base import Base, CreatedAtMixin, enum_column
from releasegate_core.db.facts import ID, JSONDocument
from releasegate_core.enums import EnvelopeStatus, ToolName


class Run(CreatedAtMixin, Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    tool: Mapped[ToolName] = mapped_column(enum_column(ToolName, "run_tool"), nullable=False)
    project_id: Mapped[str | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    package_id: Mapped[str | None] = mapped_column(
        ForeignKey("packages.id", ondelete="SET NULL"), index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timing_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False, default=0)
    model_usage: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONDocument, nullable=False, default=list
    )
    status: Mapped[EnvelopeStatus] = mapped_column(
        enum_column(EnvelopeStatus, "run_status"), nullable=False
    )


class Verdict(CreatedAtMixin, Base):
    __tablename__ = "verdicts"
    __table_args__ = (UniqueConstraint("package_id", "tool", "version"),)

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    package_id: Mapped[str] = mapped_column(
        ForeignKey("packages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool: Mapped[ToolName] = mapped_column(enum_column(ToolName, "verdict_tool"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    input_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONDocument, nullable=False)
    status: Mapped[EnvelopeStatus] = mapped_column(
        enum_column(EnvelopeStatus, "verdict_status"), nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    envelope: Mapped[dict[str, Any]] = mapped_column(JSONDocument, nullable=False)
    supersedes_id: Mapped[str | None] = mapped_column(
        ForeignKey("verdicts.id", ondelete="SET NULL")
    )
    cause: Mapped[str | None] = mapped_column(String(200))
    """Why this version exists, for example the event that invalidated the previous one."""
