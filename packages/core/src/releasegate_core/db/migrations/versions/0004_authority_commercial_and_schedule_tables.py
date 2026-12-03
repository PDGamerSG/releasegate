"""Authority, commercial and schedule tables.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "addenda",
        sa.Column("addendum_number", sa.String(length=40), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column(
            "affected_package_types",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "changes",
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
            name=op.f("fk_addenda_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_addenda_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_addenda")),
    )
    op.create_index(op.f("ix_addenda_document_id"), "addenda", ["document_id"], unique=False)
    op.create_index(op.f("ix_addenda_project_id"), "addenda", ["project_id"], unique=False)
    op.create_table(
        "authority_entries",
        sa.Column("person_name", sa.String(length=200), nullable=False),
        sa.Column(
            "role",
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
                name="authority_role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "package_types",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("value_limit", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("scope", sa.Text(), nullable=True),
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
            name=op.f("fk_authority_entries_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_authority_entries_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_authority_entries")),
    )
    op.create_index(
        op.f("ix_authority_entries_document_id"), "authority_entries", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_authority_entries_project_id"), "authority_entries", ["project_id"], unique=False
    )
    op.create_table(
        "calendars",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "workdays",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "holidays",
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
            name=op.f("fk_calendars_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_calendars_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calendars")),
    )
    op.create_index(op.f("ix_calendars_document_id"), "calendars", ["document_id"], unique=False)
    op.create_index(op.f("ix_calendars_project_id"), "calendars", ["project_id"], unique=False)
    op.create_table(
        "contract_clauses",
        sa.Column("clause_kind", sa.String(length=40), nullable=False),
        sa.Column("clause_ref", sa.String(length=80), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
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
            name=op.f("fk_contract_clauses_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_contract_clauses_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contract_clauses")),
    )
    op.create_index(
        op.f("ix_contract_clauses_document_id"), "contract_clauses", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_contract_clauses_project_id"), "contract_clauses", ["project_id"], unique=False
    )
    op.create_table(
        "delegations",
        sa.Column("from_person", sa.String(length=200), nullable=False),
        sa.Column("to_person", sa.String(length=200), nullable=False),
        sa.Column(
            "role",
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
                name="delegation_role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column(
            "package_types",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("value_limit", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("scope", sa.Text(), nullable=True),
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
            name=op.f("fk_delegations_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_delegations_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_delegations")),
    )
    op.create_index(
        op.f("ix_delegations_document_id"), "delegations", ["document_id"], unique=False
    )
    op.create_index(op.f("ix_delegations_project_id"), "delegations", ["project_id"], unique=False)
    op.create_table(
        "commercial_status",
        sa.Column("package_id", sa.String(length=40), nullable=True),
        sa.Column("price_confirmed", sa.Boolean(), nullable=True),
        sa.Column("deposit_paid", sa.Boolean(), nullable=True),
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
            name=op.f("fk_commercial_status_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["packages.id"],
            name=op.f("fk_commercial_status_package_id_packages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_commercial_status_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_commercial_status")),
    )
    op.create_index(
        op.f("ix_commercial_status_document_id"), "commercial_status", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_commercial_status_package_id"), "commercial_status", ["package_id"], unique=False
    )
    op.create_index(
        op.f("ix_commercial_status_project_id"), "commercial_status", ["project_id"], unique=False
    )
    op.create_table(
        "quotes",
        sa.Column("package_id", sa.String(length=40), nullable=True),
        sa.Column("supplier_name", sa.String(length=200), nullable=True),
        sa.Column("quote_number", sa.String(length=80), nullable=True),
        sa.Column("quote_date", sa.Date(), nullable=True),
        sa.Column("lead_time_min_weeks", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("lead_time_max_weeks", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column(
            "week_type",
            sa.Enum(
                "calendar",
                "working",
                "unstated",
                name="week_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "clock_basis",
            sa.Enum(
                "aro",
                "from_drawing_approval",
                "from_release",
                "unstated",
                name="clock_basis",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("validity_date", sa.Date(), nullable=True),
        sa.Column("transit_days", sa.Integer(), nullable=True),
        sa.Column("incoterms", sa.String(length=40), nullable=True),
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
            name=op.f("fk_quotes_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["packages.id"],
            name=op.f("fk_quotes_package_id_packages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_quotes_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quotes")),
    )
    op.create_index(op.f("ix_quotes_document_id"), "quotes", ["document_id"], unique=False)
    op.create_index(op.f("ix_quotes_package_id"), "quotes", ["package_id"], unique=False)
    op.create_index(op.f("ix_quotes_project_id"), "quotes", ["project_id"], unique=False)
    op.create_table(
        "release_authorizations",
        sa.Column("package_id", sa.String(length=40), nullable=True),
        sa.Column("signer_name", sa.String(length=200), nullable=True),
        sa.Column(
            "signer_role",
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
                name="signer_role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("signed_date", sa.Date(), nullable=True),
        sa.Column("scope_text", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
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
            name=op.f("fk_release_authorizations_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["packages.id"],
            name=op.f("fk_release_authorizations_package_id_packages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_release_authorizations_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_release_authorizations")),
    )
    op.create_index(
        op.f("ix_release_authorizations_document_id"),
        "release_authorizations",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_release_authorizations_package_id"),
        "release_authorizations",
        ["package_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_release_authorizations_project_id"),
        "release_authorizations",
        ["project_id"],
        unique=False,
    )
    op.create_table(
        "schedule_activities",
        sa.Column("package_id", sa.String(length=40), nullable=True),
        sa.Column("activity_code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("ros_date", sa.Date(), nullable=True),
        sa.Column("total_float_days", sa.Integer(), nullable=True),
        sa.Column("critical", sa.Boolean(), nullable=True),
        sa.Column("calendar_id", sa.String(length=40), nullable=True),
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
            ["calendar_id"],
            ["calendars.id"],
            name=op.f("fk_schedule_activities_calendar_id_calendars"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_schedule_activities_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["package_id"],
            ["packages.id"],
            name=op.f("fk_schedule_activities_package_id_packages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_schedule_activities_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedule_activities")),
    )
    op.create_index(
        op.f("ix_schedule_activities_calendar_id"),
        "schedule_activities",
        ["calendar_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_schedule_activities_document_id"),
        "schedule_activities",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_schedule_activities_package_id"),
        "schedule_activities",
        ["package_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_schedule_activities_project_id"),
        "schedule_activities",
        ["project_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_schedule_activities_project_id"), table_name="schedule_activities")
    op.drop_index(op.f("ix_schedule_activities_package_id"), table_name="schedule_activities")
    op.drop_index(op.f("ix_schedule_activities_document_id"), table_name="schedule_activities")
    op.drop_index(op.f("ix_schedule_activities_calendar_id"), table_name="schedule_activities")
    op.drop_table("schedule_activities")
    op.drop_index(op.f("ix_release_authorizations_project_id"), table_name="release_authorizations")
    op.drop_index(op.f("ix_release_authorizations_package_id"), table_name="release_authorizations")
    op.drop_index(
        op.f("ix_release_authorizations_document_id"), table_name="release_authorizations"
    )
    op.drop_table("release_authorizations")
    op.drop_index(op.f("ix_quotes_project_id"), table_name="quotes")
    op.drop_index(op.f("ix_quotes_package_id"), table_name="quotes")
    op.drop_index(op.f("ix_quotes_document_id"), table_name="quotes")
    op.drop_table("quotes")
    op.drop_index(op.f("ix_commercial_status_project_id"), table_name="commercial_status")
    op.drop_index(op.f("ix_commercial_status_package_id"), table_name="commercial_status")
    op.drop_index(op.f("ix_commercial_status_document_id"), table_name="commercial_status")
    op.drop_table("commercial_status")
    op.drop_index(op.f("ix_delegations_project_id"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_document_id"), table_name="delegations")
    op.drop_table("delegations")
    op.drop_index(op.f("ix_contract_clauses_project_id"), table_name="contract_clauses")
    op.drop_index(op.f("ix_contract_clauses_document_id"), table_name="contract_clauses")
    op.drop_table("contract_clauses")
    op.drop_index(op.f("ix_calendars_project_id"), table_name="calendars")
    op.drop_index(op.f("ix_calendars_document_id"), table_name="calendars")
    op.drop_table("calendars")
    op.drop_index(op.f("ix_authority_entries_project_id"), table_name="authority_entries")
    op.drop_index(op.f("ix_authority_entries_document_id"), table_name="authority_entries")
    op.drop_table("authority_entries")
    op.drop_index(op.f("ix_addenda_project_id"), table_name="addenda")
    op.drop_index(op.f("ix_addenda_document_id"), table_name="addenda")
    op.drop_table("addenda")
