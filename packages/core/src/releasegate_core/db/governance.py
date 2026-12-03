"""Authority, contract, commercial and schedule facts."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from releasegate_core.db.base import Base, enum_column
from releasegate_core.db.facts import FactMixin, JSONDocument
from releasegate_core.enums import ClockBasis, Role, WeekType


class AuthorityEntry(FactMixin, Base):
    """One row of the authority matrix: who may approve what, up to which value."""

    __tablename__ = "authority_entries"

    person_name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[Role] = mapped_column(enum_column(Role, "authority_role"), nullable=False)
    package_types: Mapped[list[str]] = mapped_column(JSONDocument, nullable=False, default=list)
    value_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    scope: Mapped[str | None] = mapped_column(Text)


class Delegation(FactMixin, Base):
    """A temporary transfer of approval authority, valid between two dates."""

    __tablename__ = "delegations"

    from_person: Mapped[str] = mapped_column(String(200), nullable=False)
    to_person: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[Role] = mapped_column(enum_column(Role, "delegation_role"), nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    package_types: Mapped[list[str]] = mapped_column(JSONDocument, nullable=False, default=list)
    value_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    scope: Mapped[str | None] = mapped_column(Text)


class ContractClause(FactMixin, Base):
    __tablename__ = "contract_clauses"

    clause_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    """precedence, shop_drawing_approval, deviation_disclosure or early_release."""
    clause_ref: Mapped[str | None] = mapped_column(String(80))
    text: Mapped[str] = mapped_column(Text, nullable=False)


class Addendum(FactMixin, Base):
    __tablename__ = "addenda"

    addendum_number: Mapped[str] = mapped_column(String(40), nullable=False)
    issue_date: Mapped[date | None] = mapped_column(Date)
    affected_package_types: Mapped[list[str]] = mapped_column(
        JSONDocument, nullable=False, default=list
    )
    changes: Mapped[dict[str, Any]] = mapped_column(JSONDocument, nullable=False, default=dict)


class ReleaseAuthorization(FactMixin, Base):
    """A written early or partial release authorization (R9)."""

    __tablename__ = "release_authorizations"

    package_id: Mapped[str | None] = mapped_column(
        ForeignKey("packages.id", ondelete="SET NULL"), index=True
    )
    signer_name: Mapped[str | None] = mapped_column(String(200))
    signer_role: Mapped[Role | None] = mapped_column(enum_column(Role, "signer_role"))
    signed_date: Mapped[date | None] = mapped_column(Date)
    scope_text: Mapped[str] = mapped_column(Text, nullable=False)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)


class CommercialStatus(FactMixin, Base):
    __tablename__ = "commercial_status"

    package_id: Mapped[str | None] = mapped_column(
        ForeignKey("packages.id", ondelete="SET NULL"), index=True
    )
    price_confirmed: Mapped[bool | None] = mapped_column(Boolean)
    deposit_paid: Mapped[bool | None] = mapped_column(Boolean)


class Quote(FactMixin, Base):
    __tablename__ = "quotes"

    package_id: Mapped[str | None] = mapped_column(
        ForeignKey("packages.id", ondelete="SET NULL"), index=True
    )
    supplier_name: Mapped[str | None] = mapped_column(String(200))
    quote_number: Mapped[str | None] = mapped_column(String(80))
    quote_date: Mapped[date | None] = mapped_column(Date)
    lead_time_min_weeks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    lead_time_max_weeks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    week_type: Mapped[WeekType] = mapped_column(
        enum_column(WeekType, "week_type"), nullable=False, default=WeekType.UNSTATED
    )
    clock_basis: Mapped[ClockBasis] = mapped_column(
        enum_column(ClockBasis, "clock_basis"), nullable=False, default=ClockBasis.UNSTATED
    )
    validity_date: Mapped[date | None] = mapped_column(Date)
    transit_days: Mapped[int | None] = mapped_column(Integer)
    incoterms: Mapped[str | None] = mapped_column(String(40))


class Calendar(FactMixin, Base):
    __tablename__ = "calendars"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    workdays: Mapped[list[int]] = mapped_column(JSONDocument, nullable=False, default=list)
    holidays: Mapped[list[str]] = mapped_column(JSONDocument, nullable=False, default=list)


class ScheduleActivity(FactMixin, Base):
    __tablename__ = "schedule_activities"

    package_id: Mapped[str | None] = mapped_column(
        ForeignKey("packages.id", ondelete="SET NULL"), index=True
    )
    activity_code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    ros_date: Mapped[date | None] = mapped_column(Date)
    total_float_days: Mapped[int | None] = mapped_column(Integer)
    critical: Mapped[bool | None] = mapped_column(Boolean)
    calendar_id: Mapped[str | None] = mapped_column(
        ForeignKey("calendars.id", ondelete="SET NULL"), index=True
    )
