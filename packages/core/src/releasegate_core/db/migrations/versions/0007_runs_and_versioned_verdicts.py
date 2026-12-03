"""Runs and versioned verdicts.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "tool",
            sa.Enum(
                "ingest_documents",
                "resolve_controlling_records",
                "match_configuration",
                "check_authority",
                "track_review_notes",
                "check_release_readiness",
                "compute_release_window",
                "rank_release_priority",
                "draft_actions",
                "watch_changes",
                name="run_tool",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("project_id", sa.String(length=40), nullable=True),
        sa.Column("package_id", sa.String(length=40), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timing_ms", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column(
            "model_usage",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "ready",
                "ready_partial",
                "blocked",
                "needs_human",
                "ok",
                "error",
                name="run_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["packages.id"],
            name=op.f("fk_runs_package_id_packages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_runs_project_id_projects"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_runs")),
    )
    op.create_index(op.f("ix_runs_package_id"), "runs", ["package_id"], unique=False)
    op.create_index(op.f("ix_runs_project_id"), "runs", ["project_id"], unique=False)
    op.create_table(
        "verdicts",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("run_id", sa.String(length=40), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("package_id", sa.String(length=40), nullable=False),
        sa.Column(
            "tool",
            sa.Enum(
                "ingest_documents",
                "resolve_controlling_records",
                "match_configuration",
                "check_authority",
                "track_review_notes",
                "check_release_readiness",
                "compute_release_window",
                "rank_release_priority",
                "draft_actions",
                "watch_changes",
                name="verdict_tool",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("input_snapshot_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "input_snapshot",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "ready",
                "ready_partial",
                "blocked",
                "needs_human",
                "ok",
                "error",
                name="verdict_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column(
            "envelope",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("supersedes_id", sa.String(length=40), nullable=True),
        sa.Column("cause", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["packages.id"],
            name=op.f("fk_verdicts_package_id_packages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_verdicts_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name=op.f("fk_verdicts_run_id_runs"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["supersedes_id"],
            ["verdicts.id"],
            name=op.f("fk_verdicts_supersedes_id_verdicts"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verdicts")),
        sa.UniqueConstraint("package_id", "tool", "version", name=op.f("uq_verdicts_package_id")),
    )
    op.create_index(
        op.f("ix_verdicts_input_snapshot_hash"), "verdicts", ["input_snapshot_hash"], unique=False
    )
    op.create_index(op.f("ix_verdicts_package_id"), "verdicts", ["package_id"], unique=False)
    op.create_index(op.f("ix_verdicts_project_id"), "verdicts", ["project_id"], unique=False)
    op.create_index(op.f("ix_verdicts_run_id"), "verdicts", ["run_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_verdicts_run_id"), table_name="verdicts")
    op.drop_index(op.f("ix_verdicts_project_id"), table_name="verdicts")
    op.drop_index(op.f("ix_verdicts_package_id"), table_name="verdicts")
    op.drop_index(op.f("ix_verdicts_input_snapshot_hash"), table_name="verdicts")
    op.drop_table("verdicts")
    op.drop_index(op.f("ix_runs_project_id"), table_name="runs")
    op.drop_index(op.f("ix_runs_package_id"), table_name="runs")
    op.drop_table("runs")
