"""Procurement and submittal tables.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "purchase_orders",
        sa.Column("package_id", sa.String(length=40), nullable=True),
        sa.Column("po_number", sa.String(length=80), nullable=False),
        sa.Column("supplier_name", sa.String(length=200), nullable=True),
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("document_id", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_purchase_orders_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["packages.id"],
            name=op.f("fk_purchase_orders_package_id_packages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_purchase_orders_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_orders")),
        sa.UniqueConstraint("project_id", "po_number", name=op.f("uq_purchase_orders_project_id")),
    )
    op.create_index(
        op.f("ix_purchase_orders_document_id"), "purchase_orders", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_purchase_orders_package_id"), "purchase_orders", ["package_id"], unique=False
    )
    op.create_index(
        op.f("ix_purchase_orders_project_id"), "purchase_orders", ["project_id"], unique=False
    )
    op.create_table(
        "submittals",
        sa.Column("package_id", sa.String(length=40), nullable=True),
        sa.Column("submittal_number", sa.String(length=80), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("spec_section", sa.String(length=40), nullable=True),
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("document_id", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_submittals_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["packages.id"],
            name=op.f("fk_submittals_package_id_packages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_submittals_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submittals")),
        sa.UniqueConstraint(
            "project_id", "submittal_number", name=op.f("uq_submittals_project_id")
        ),
    )
    op.create_index(op.f("ix_submittals_document_id"), "submittals", ["document_id"], unique=False)
    op.create_index(op.f("ix_submittals_package_id"), "submittals", ["package_id"], unique=False)
    op.create_index(op.f("ix_submittals_project_id"), "submittals", ["project_id"], unique=False)
    op.create_table(
        "po_revisions",
        sa.Column("purchase_order_id", sa.String(length=40), nullable=False),
        sa.Column("revision", sa.String(length=20), nullable=False),
        sa.Column("revision_date", sa.Date(), nullable=True),
        sa.Column("executed", sa.Boolean(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("supersedes_revision", sa.String(length=20), nullable=True),
        sa.Column("change_summary", sa.Text(), nullable=True),
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("document_id", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_po_revisions_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_po_revisions_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_id"],
            ["purchase_orders.id"],
            name=op.f("fk_po_revisions_purchase_order_id_purchase_orders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_po_revisions")),
    )
    op.create_index(
        op.f("ix_po_revisions_document_id"), "po_revisions", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_po_revisions_project_id"), "po_revisions", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_po_revisions_purchase_order_id"),
        "po_revisions",
        ["purchase_order_id"],
        unique=False,
    )
    op.create_table(
        "submittal_revisions",
        sa.Column("submittal_id", sa.String(length=40), nullable=False),
        sa.Column("revision", sa.String(length=20), nullable=False),
        sa.Column("revision_date", sa.Date(), nullable=True),
        sa.Column(
            "attributes",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("document_id", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_submittal_revisions_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_submittal_revisions_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["submittal_id"],
            ["submittals.id"],
            name=op.f("fk_submittal_revisions_submittal_id_submittals"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submittal_revisions")),
    )
    op.create_index(
        op.f("ix_submittal_revisions_document_id"),
        "submittal_revisions",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_submittal_revisions_project_id"),
        "submittal_revisions",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_submittal_revisions_submittal_id"),
        "submittal_revisions",
        ["submittal_id"],
        unique=False,
    )
    op.create_table(
        "transmittals",
        sa.Column("submittal_id", sa.String(length=40), nullable=True),
        sa.Column("transmittal_number", sa.String(length=80), nullable=True),
        sa.Column("transmittal_date", sa.Date(), nullable=True),
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("document_id", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_transmittals_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_transmittals_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["submittal_id"],
            ["submittals.id"],
            name=op.f("fk_transmittals_submittal_id_submittals"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transmittals")),
    )
    op.create_index(
        op.f("ix_transmittals_document_id"), "transmittals", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_transmittals_project_id"), "transmittals", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_transmittals_submittal_id"), "transmittals", ["submittal_id"], unique=False
    )
    op.create_table(
        "po_lines",
        sa.Column("po_revision_id", sa.String(length=40), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.String(length=40), nullable=True),
        sa.Column(
            "attributes",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("document_id", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_po_lines_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["po_revision_id"],
            ["po_revisions.id"],
            name=op.f("fk_po_lines_po_revision_id_po_revisions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_po_lines_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_po_lines")),
    )
    op.create_index(op.f("ix_po_lines_document_id"), "po_lines", ["document_id"], unique=False)
    op.create_index(
        op.f("ix_po_lines_po_revision_id"), "po_lines", ["po_revision_id"], unique=False
    )
    op.create_index(op.f("ix_po_lines_project_id"), "po_lines", ["project_id"], unique=False)
    op.create_table(
        "review_notes",
        sa.Column("submittal_revision_id", sa.String(length=40), nullable=True),
        sa.Column("note_number", sa.String(length=20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=True),
        sa.Column("blocking", sa.Boolean(), nullable=False),
        sa.Column("classification_basis", sa.Text(), nullable=False),
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("document_id", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_review_notes_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_review_notes_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["submittal_revision_id"],
            ["submittal_revisions.id"],
            name=op.f("fk_review_notes_submittal_revision_id_submittal_revisions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_notes")),
    )
    op.create_index(
        op.f("ix_review_notes_document_id"), "review_notes", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_review_notes_project_id"), "review_notes", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_review_notes_submittal_revision_id"),
        "review_notes",
        ["submittal_revision_id"],
        unique=False,
    )
    op.create_table(
        "stamps",
        sa.Column("transmittal_id", sa.String(length=40), nullable=True),
        sa.Column(
            "disposition",
            sa.Enum(
                "approved",
                "approved_as_noted",
                "revise_and_resubmit",
                "rejected",
                "for_record_only",
                name="disposition",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("reviewer_name", sa.String(length=200), nullable=True),
        sa.Column(
            "reviewer_role",
            sa.Enum(
                "buyer",
                "procurement_manager",
                "project_engineer",
                "engineer_of_record",
                "project_manager",
                "owner_representative",
                "supplier",
                "contracts_manager",
                "document_controller",
                "scheduler",
                name="reviewer_role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("stamp_date", sa.Date(), nullable=True),
        sa.Column("applies_to_revision", sa.String(length=20), nullable=True),
        sa.Column("readability", sa.String(length=20), nullable=False),
        sa.Column(
            "method",
            sa.Enum(
                "native_text",
                "ocr",
                "vision",
                "spreadsheet",
                "email",
                "schedule",
                "structured_input",
                "manual",
                name="stamp_method",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("document_id", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_stamps_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_stamps_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["transmittal_id"],
            ["transmittals.id"],
            name=op.f("fk_stamps_transmittal_id_transmittals"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stamps")),
    )
    op.create_index(op.f("ix_stamps_document_id"), "stamps", ["document_id"], unique=False)
    op.create_index(op.f("ix_stamps_project_id"), "stamps", ["project_id"], unique=False)
    op.create_index(op.f("ix_stamps_transmittal_id"), "stamps", ["transmittal_id"], unique=False)
    op.create_table(
        "note_closures",
        sa.Column("review_note_id", sa.String(length=40), nullable=False),
        sa.Column("closed_by", sa.String(length=200), nullable=True),
        sa.Column(
            "closer_role",
            sa.Enum(
                "buyer",
                "procurement_manager",
                "project_engineer",
                "engineer_of_record",
                "project_manager",
                "owner_representative",
                "supplier",
                "contracts_manager",
                "document_controller",
                "scheduler",
                name="closer_role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("closure_date", sa.Date(), nullable=True),
        sa.Column("full_coverage", sa.Boolean(), nullable=True),
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("document_id", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_note_closures_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_note_closures_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["review_note_id"],
            ["review_notes.id"],
            name=op.f("fk_note_closures_review_note_id_review_notes"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_note_closures")),
    )
    op.create_index(
        op.f("ix_note_closures_document_id"), "note_closures", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_note_closures_project_id"), "note_closures", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_note_closures_review_note_id"), "note_closures", ["review_note_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_note_closures_review_note_id"), table_name="note_closures")
    op.drop_index(op.f("ix_note_closures_project_id"), table_name="note_closures")
    op.drop_index(op.f("ix_note_closures_document_id"), table_name="note_closures")
    op.drop_table("note_closures")
    op.drop_index(op.f("ix_stamps_transmittal_id"), table_name="stamps")
    op.drop_index(op.f("ix_stamps_project_id"), table_name="stamps")
    op.drop_index(op.f("ix_stamps_document_id"), table_name="stamps")
    op.drop_table("stamps")
    op.drop_index(op.f("ix_review_notes_submittal_revision_id"), table_name="review_notes")
    op.drop_index(op.f("ix_review_notes_project_id"), table_name="review_notes")
    op.drop_index(op.f("ix_review_notes_document_id"), table_name="review_notes")
    op.drop_table("review_notes")
    op.drop_index(op.f("ix_po_lines_project_id"), table_name="po_lines")
    op.drop_index(op.f("ix_po_lines_po_revision_id"), table_name="po_lines")
    op.drop_index(op.f("ix_po_lines_document_id"), table_name="po_lines")
    op.drop_table("po_lines")
    op.drop_index(op.f("ix_transmittals_submittal_id"), table_name="transmittals")
    op.drop_index(op.f("ix_transmittals_project_id"), table_name="transmittals")
    op.drop_index(op.f("ix_transmittals_document_id"), table_name="transmittals")
    op.drop_table("transmittals")
    op.drop_index(op.f("ix_submittal_revisions_submittal_id"), table_name="submittal_revisions")
    op.drop_index(op.f("ix_submittal_revisions_project_id"), table_name="submittal_revisions")
    op.drop_index(op.f("ix_submittal_revisions_document_id"), table_name="submittal_revisions")
    op.drop_table("submittal_revisions")
    op.drop_index(op.f("ix_po_revisions_purchase_order_id"), table_name="po_revisions")
    op.drop_index(op.f("ix_po_revisions_project_id"), table_name="po_revisions")
    op.drop_index(op.f("ix_po_revisions_document_id"), table_name="po_revisions")
    op.drop_table("po_revisions")
    op.drop_index(op.f("ix_submittals_project_id"), table_name="submittals")
    op.drop_index(op.f("ix_submittals_package_id"), table_name="submittals")
    op.drop_index(op.f("ix_submittals_document_id"), table_name="submittals")
    op.drop_table("submittals")
    op.drop_index(op.f("ix_purchase_orders_project_id"), table_name="purchase_orders")
    op.drop_index(op.f("ix_purchase_orders_package_id"), table_name="purchase_orders")
    op.drop_index(op.f("ix_purchase_orders_document_id"), table_name="purchase_orders")
    op.drop_table("purchase_orders")
