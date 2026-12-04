"""Builders for check_authority tests: one synthetic generator package on project Delta."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from releasegate_core.enums import AuthorityAction, Disposition, PackageType, Role
from releasegate_core.policy import Policy
from releasegate_core.records import (
    AuthorityEntry,
    Delegation,
    Grounded,
    PoRevision,
    ReleaseAuthorization,
    Stamp,
    SubmittalRevision,
)
from releasegate_rules.authority import AuthorityResult, check_authority
from releasegate_rules.controlling import resolve_controlling_records

from .conftest import cite, make_policy, make_records

EOR = "Carys Lindqvist"
PE = "Tamsin Deverell"
OWNER = "Yusuf Zielinski"
OWNER_DELEGATE = "Rhea Ravindran"
SIGNED = date(2026, 6, 17)
VALUE = Decimal(722000)
SUBMITTAL = "26 32 13-105"


def g[T](value: T, quote: str, doc: str) -> Grounded[T]:
    return Grounded[T](value=value, evidence=cite(quote, doc_id=doc))


def row(
    name: str,
    role: Role,
    actions: list[AuthorityAction] | None = None,
    *,
    types: list[PackageType] | None = None,
    limit: int | None = None,
    start: date | None = date(2026, 1, 26),
    end: date | None = None,
    scope: str | None = None,
) -> AuthorityEntry:
    doc = "delta-authority-matrix"
    return AuthorityEntry(
        doc_id=doc,
        person_name=g(name, name, doc),
        role=g(role, role.value.replace("_", " "), doc),
        actions=[AuthorityAction.APPROVE_SUBMITTAL] if actions is None else actions,
        actions_evidence=cite("Approve submittals: Y", doc_id=doc),
        package_types=types or [],
        value_limit=g(Decimal(limit), f"{limit:,}", doc) if limit is not None else None,
        effective_date=g(start, start.isoformat(), doc) if start else None,
        end_date=g(end, end.isoformat(), doc) if end else None,
        scope=g(scope, scope, doc) if scope else None,
    )


MATRIX = [
    row(EOR, Role.ENGINEER_OF_RECORD, types=[PackageType.GENERATOR, PackageType.SWITCHGEAR]),
    row(
        OWNER,
        Role.OWNER_REPRESENTATIVE,
        [AuthorityAction.EARLY_RELEASE, AuthorityAction.APPROVE_SUBMITTAL],
        limit=5_000_000,
    ),
    row("Zara Eskildsen", Role.PROCUREMENT_MANAGER, [AuthorityAction.APPROVE_CHANGE_ORDER]),
]


def delegation(
    start: date | None,
    end: date | None,
    *,
    to: str = PE,
    by: str = EOR,
    role: Role | None = Role.ENGINEER_OF_RECORD,
    types: list[PackageType] | None = None,
    limit: int | None = 1_444_000,
    actions: list[AuthorityAction] | None = None,
    zone: str | None = None,
    reference: str = "DEL-D105",
) -> Delegation:
    doc = reference.lower()
    return Delegation(
        doc_id=doc,
        reference=g(reference, reference, doc),
        from_person=g(by, by, doc),
        to_person=g(to, to, doc),
        role=g(role, role.value, doc) if role else None,
        start_date=g(start, start.isoformat(), doc) if start else None,
        end_date=g(end, end.isoformat(), doc) if end else None,
        package_types=[PackageType.GENERATOR] if types is None else types,
        value_limit=g(Decimal(limit), f"{limit:,}", doc) if limit is not None else None,
        actions=[AuthorityAction.APPROVE_SUBMITTAL] if actions is None else actions,
        timezone=zone,
    )


def stamp_by(
    name: str | None, day: date | None = SIGNED, role: Role | None = None, doc: str = "dt-510"
) -> Stamp:
    return Stamp(
        doc_id=doc,
        submittal_number=g(SUBMITTAL, SUBMITTAL, doc),
        applies_to_revision=g("A", "Rev A", doc),
        disposition=g(Disposition.APPROVED, "APPROVED", doc),
        reviewer_name=g(name, name, doc) if name else None,
        reviewer_role=g(role, role.value, doc) if role else None,
        stamp_date=g(day, day.isoformat(), doc) if day else None,
    )


def release_by(
    name: str, *, day: date | None = None, at: datetime | None = None, doc: str = "email-1"
) -> ReleaseAuthorization:
    return ReleaseAuthorization(
        doc_id=doc,
        signer_name=g(name, name, doc),
        signed_date=g(day, day.isoformat(), doc) if day else None,
        signed_at=g(at, at.isoformat(), doc) if at else None,
        scope_text=g("sections 1 and 2", "sections 1 and 2", doc),
    )


def po(value: Decimal | None = VALUE) -> PoRevision:
    doc = "po-del-2315-r0"
    return PoRevision(
        doc_id=doc,
        po_number=g("PO-DEL-2315", "PO-DEL-2315", doc),
        revision=g("0", "Revision 0", doc),
        revision_date=g(date(2026, 4, 20), "2026-04-20", doc),
        executed=g(True, "Signed", doc),
        total_value=g(value, f"{value:,}", doc) if value is not None else None,
    )


def submittal() -> SubmittalRevision:
    doc = "sub-gen-d105-a"
    return SubmittalRevision(
        doc_id=doc,
        submittal_number=g(SUBMITTAL, SUBMITTAL, doc),
        revision=g("A", "Rev A", doc),
        revision_date=g(date(2026, 6, 1), "2026-06-01", doc),
    )


def run(
    stamps: list[Stamp],
    *,
    matrix: list[AuthorityEntry] | None = None,
    delegations: list[Delegation] | None = None,
    releases: list[ReleaseAuthorization] | None = None,
    value: Decimal | None = VALUE,
    policy: Policy | None = None,
    **records: Any,
) -> AuthorityResult:
    package = make_records(
        project_id="DELTA",
        package_id="GEN-D105",
        package_type=PackageType.GENERATOR,
        po_revisions=[po(value)],
        submittal_revisions=[submittal()],
        stamps=stamps,
        authority_entries=MATRIX if matrix is None else matrix,
        delegations=delegations or [],
        release_authorizations=releases or [],
        **records,
    )
    policy = policy or make_policy(project_id="DELTA", timezone="America/Chicago")
    return check_authority(package, resolve_controlling_records(package, policy), policy)
