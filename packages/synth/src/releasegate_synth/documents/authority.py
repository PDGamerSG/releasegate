"""Authority matrices and delegation letters.

An authority matrix says who may approve what: which package types, up to which value,
for which actions, and over which dates. A delegation hands one person's authority to
another for a stated scope and period. Release decisions depend on both, and the classic
failures are delegations that expired the day before signing, start in the future, cover
the wrong package type, or cap a value below the order (SPEC §18 case 5).
"""

from __future__ import annotations

import io
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from pydantic import BaseModel, ConfigDict, Field, model_validator
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Spacer

from releasegate_core.enums import PackageType, Role
from releasegate_synth.documents.office import EmailSpec, at, normalize_zip, render_eml
from releasegate_synth.documents.pdf import TIMES, Styles, render_pdf
from releasegate_synth.registry import SyntheticOrganization, SyntheticPerson


class AuthorityAction(StrEnum):
    APPROVE_SUBMITTAL = "approve_submittal"
    RELEASE_TO_MANUFACTURE = "release_to_manufacture"
    EARLY_RELEASE = "early_release"
    APPROVE_CHANGE_ORDER = "approve_change_order"


ACTION_WORDS: dict[AuthorityAction, str] = {
    AuthorityAction.APPROVE_SUBMITTAL: "approve shop drawings and submittals",
    AuthorityAction.RELEASE_TO_MANUFACTURE: "authorize release to manufacture",
    AuthorityAction.EARLY_RELEASE: "authorize early or partial release",
    AuthorityAction.APPROVE_CHANGE_ORDER: "approve purchase order changes",
}


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AuthorityEntry(_Model):
    person: SyntheticPerson
    role: Role
    package_types: Annotated[tuple[PackageType, ...], Field(min_length=1)]
    actions: Annotated[tuple[AuthorityAction, ...], Field(min_length=1)]
    max_value: Annotated[Decimal, Field(gt=0)] | None = None
    """``None`` means no value limit."""
    effective_from: date
    effective_to: date | None = None


class AuthorityMatrix(_Model):
    synthetic: Literal[True] = True
    project_code: str
    project_name: str
    organization: SyntheticOrganization
    issued: date
    revision: Annotated[int, Field(ge=0)] = 0
    currency: Literal["USD", "EUR", "INR"] = "USD"
    entries: Annotated[list[AuthorityEntry], Field(min_length=1)]


def _types(types: tuple[PackageType, ...]) -> str:
    return ", ".join(t.value for t in types)


def render_authority_xlsx(matrix: AuthorityMatrix) -> bytes:
    """The matrix as an xlsx workbook. Same matrix, same bytes."""
    workbook = Workbook()
    sheet = workbook.create_sheet("Authority matrix", 0)
    del workbook[workbook.sheetnames[1]]
    sheet.title = "Authority matrix"
    sheet["A1"] = f"{matrix.organization.name} - Approval authority matrix"
    sheet["A1"].font = Font(bold=True, size=13)
    sheet["A2"] = f"Project: {matrix.project_code} - {matrix.project_name}"
    sheet["A3"] = f"Issued {matrix.issued.isoformat()}, revision {matrix.revision}"
    sheet["A4"] = "SYNTHETIC DATA generated for ReleaseGate evaluation. All names are fictional."
    sheet["A4"].font = Font(italic=True, size=8)
    header = [
        "Name",
        "Role",
        "Email",
        "Package types",
        "Approve submittals",
        "Release to manufacture",
        "Early release",
        "Approve PO changes",
        f"Value limit ({matrix.currency})",
        "Effective from",
        "Effective to",
    ]
    sheet.append([])
    sheet.append(header)
    header_row = sheet.max_row
    for cell in sheet[header_row]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDDDDD")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for entry in matrix.entries:
        sheet.append(
            [
                entry.person.name,
                entry.role.value.replace("_", " "),
                entry.person.email,
                _types(entry.package_types),
                *(
                    "Y" if action in entry.actions else ""
                    for action in (
                        AuthorityAction.APPROVE_SUBMITTAL,
                        AuthorityAction.RELEASE_TO_MANUFACTURE,
                        AuthorityAction.EARLY_RELEASE,
                        AuthorityAction.APPROVE_CHANGE_ORDER,
                    )
                ),
                float(entry.max_value) if entry.max_value is not None else "No limit",
                entry.effective_from,
                entry.effective_to if entry.effective_to is not None else "Until revoked",
            ]
        )
        row = sheet.max_row
        sheet.cell(row=row, column=10).number_format = "yyyy-mm-dd"
        sheet.cell(row=row, column=11).number_format = "yyyy-mm-dd"
        sheet.cell(row=row, column=9).number_format = "#,##0"
    for column, width in zip(
        "ABCDEFGHIJK", (22, 22, 40, 34, 11, 11, 11, 11, 16, 14, 14), strict=True
    ):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = sheet.cell(row=header_row + 1, column=1)
    fixed = at(matrix.issued.year, matrix.issued.month, matrix.issued.day, 9, 0, "UTC")
    workbook.properties.creator = matrix.organization.name
    workbook.properties.title = "Approval authority matrix (synthetic)"
    workbook.properties.keywords = "synthetic, ReleaseGate"
    workbook.properties.created = fixed.replace(tzinfo=None)
    workbook.properties.modified = fixed.replace(tzinfo=None)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return normalize_zip(buffer.getvalue())


# --- Delegations ------------------------------------------------------------------------


class DelegationCase(StrEnum):
    """What a delegation is built to test, relative to one act (a signature)."""

    VALID = "valid"
    EXPIRED = "expired"
    """Ended before the act, by default the day before."""
    FUTURE_DATED = "future_dated"
    """Starts after the act."""
    OUT_OF_SCOPE = "out_of_scope"
    """Does not cover the package type of the act."""
    OVER_VALUE = "over_value"
    """Caps a value below the value of the act."""


class Delegation(_Model):
    synthetic: Literal[True] = True
    reference: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$")]
    project_code: str
    project_name: str
    organization: SyntheticOrganization
    delegator: SyntheticPerson
    delegate: SyntheticPerson
    role: Role
    """The role whose authority is delegated."""
    package_types: Annotated[tuple[PackageType, ...], Field(min_length=1)]
    actions: Annotated[tuple[AuthorityAction, ...], Field(min_length=1)]
    max_value: Annotated[Decimal, Field(gt=0)] | None = None
    currency: Literal["USD", "EUR", "INR"] = "USD"
    valid_from: date
    valid_to: date
    issued: date
    reason: str = "planned leave"

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.valid_to < self.valid_from:
            raise ValueError("valid_to is before valid_from")
        if self.delegator.id == self.delegate.id:
            raise ValueError("a person cannot delegate to themselves")
        return self


def delegation_for_case(
    case: DelegationCase,
    *,
    reference: str,
    project_code: str,
    project_name: str,
    organization: SyntheticOrganization,
    delegator: SyntheticPerson,
    delegate: SyntheticPerson,
    role: Role,
    act_date: date,
    act_package_type: PackageType,
    act_value: Decimal,
    actions: tuple[AuthorityAction, ...] = (AuthorityAction.APPROVE_SUBMITTAL,),
    days_off: int = 1,
) -> Delegation:
    """A delegation built so that the act it is tested against falls into ``case``."""
    valid_from = act_date - timedelta(days=14)
    valid_to = act_date + timedelta(days=14)
    package_types: tuple[PackageType, ...] = (act_package_type,)
    max_value: Decimal | None = act_value * 2
    if case is DelegationCase.EXPIRED:
        valid_to = act_date - timedelta(days=days_off)
    elif case is DelegationCase.FUTURE_DATED:
        valid_from = act_date + timedelta(days=days_off)
        valid_to = valid_from + timedelta(days=21)
    elif case is DelegationCase.OUT_OF_SCOPE:
        others = [t for t in PackageType if t not in {act_package_type, PackageType.OTHER}]
        package_types = tuple(others[:2])
    elif case is DelegationCase.OVER_VALUE:
        max_value = (act_value / 2).quantize(Decimal(1000))
    return Delegation(
        reference=reference,
        project_code=project_code,
        project_name=project_name,
        organization=organization,
        delegator=delegator,
        delegate=delegate,
        role=role,
        package_types=package_types,
        actions=actions,
        max_value=max_value,
        valid_from=valid_from,
        valid_to=valid_to,
        issued=min(valid_from, act_date) - timedelta(days=3),
    )


def _long(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def _scope_sentence(delegation: Delegation) -> str:
    actions = " and ".join(ACTION_WORDS[a] for a in delegation.actions)
    types = ", ".join(t.value for t in delegation.package_types)
    limit = (
        f"up to a value of {delegation.currency} {delegation.max_value:,.0f} per order"
        if delegation.max_value is not None
        else "without a value limit"
    )
    return f"to {actions} for {types} packages on {delegation.project_name}, {limit}"


def render_delegation_pdf(delegation: Delegation) -> bytes:
    """A signed delegation letter on the organization's letterhead."""
    styles = Styles(TIMES, base_size=11)
    role = delegation.role.value.replace("_", " ")
    story: list[Flowable] = [
        styles.para(delegation.organization.name, size=14, bold=True),
        styles.para(delegation.organization.city, size=9, space_after=10),
        styles.para(_long(delegation.issued)),
        styles.para(f"Reference: {delegation.reference}", space_after=8),
        styles.para("DELEGATION OF AUTHORITY", size=12, bold=True, space_after=8),
        styles.para(
            f"I, {delegation.delegator.name}, {delegation.delegator.title}, acting as "
            f"{role}, delegate to {delegation.delegate.name}, {delegation.delegate.title}, "
            f"my authority {_scope_sentence(delegation)}.",
            space_after=6,
        ),
        styles.para(
            f"This delegation is effective from {_long(delegation.valid_from)} through "
            f"{_long(delegation.valid_to)} inclusive, and lapses automatically at the end "
            "of that period.",
            space_after=6,
        ),
        styles.para(f"Reason: {delegation.reason}.", space_after=14),
        styles.para(f"/s/ {delegation.delegator.name}", bold=True),
        styles.para(delegation.delegator.title),
        Spacer(1, 8 * mm),
        styles.para(f"Acknowledged: /s/ {delegation.delegate.name}"),
    ]
    return render_pdf(
        story,
        title=f"Delegation of authority {delegation.reference}",
        author=delegation.organization.name,
        subject="Synthetic delegation letter",
        page_size=LETTER,
        fonts=TIMES,
        margins_mm=25,
    )


def delegation_email(
    delegation: Delegation, recipients: tuple[SyntheticPerson, ...], zone: str = "UTC"
) -> EmailSpec:
    """The same delegation announced by email, in looser wording."""
    sent = at(delegation.issued.year, delegation.issued.month, delegation.issued.day, 16, 42, zone)
    body = (
        f"All,\n\nI'm out from {_long(delegation.valid_from)} to {_long(delegation.valid_to)}. "
        f"While I'm away {delegation.delegate.name} has my sign-off "
        f"{_scope_sentence(delegation)}.\n\n"
        f"Reference {delegation.reference}.\n\nThanks,\n{delegation.delegator.name}\n"
        f"{delegation.delegator.title}, {delegation.organization.name}"
    )
    return EmailSpec(
        message_id=f"delegation-{delegation.reference.lower()}",
        sent=sent,
        sender=delegation.delegator,
        to=(delegation.delegate, *recipients),
        subject=f"Delegation of authority while away ({delegation.reference})",
        body=body,
    )


def render_delegation_eml(
    delegation: Delegation, recipients: tuple[SyntheticPerson, ...], zone: str = "UTC"
) -> bytes:
    return render_eml(delegation_email(delegation, recipients, zone))
