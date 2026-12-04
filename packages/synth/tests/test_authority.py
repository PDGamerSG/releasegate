from __future__ import annotations

import email
import io
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal
from email import policy
from typing import Any, cast

import pytest
from openpyxl import load_workbook

from releasegate_core.enums import PackageType, Role
from releasegate_synth.documents.authority import (
    AuthorityAction,
    AuthorityEntry,
    AuthorityMatrix,
    Delegation,
    DelegationCase,
    delegation_for_case,
    render_authority_xlsx,
    render_delegation_eml,
    render_delegation_pdf,
)
from releasegate_synth.registry import World

from .conftest import pdf_text

ACT = date(2026, 8, 21)
VALUE = Decimal("1268500")


def _matrix(world: World) -> AuthorityMatrix:
    project = world.project("ALPHA")
    engineer = world.organization(project.engineer_id)
    owner = world.organization(project.owner_id)
    eors = world.people_at(engineer.id, Role.ENGINEER_OF_RECORD)
    rep = world.people_at(owner.id, Role.OWNER_REPRESENTATIVE)[0]
    return AuthorityMatrix(
        project_code=project.code,
        project_name=project.name,
        organization=owner,
        issued=date(2026, 5, 4),
        entries=[
            AuthorityEntry(
                person=eors[0],
                role=Role.ENGINEER_OF_RECORD,
                package_types=(PackageType.SWITCHGEAR, PackageType.TRANSFORMER),
                actions=(AuthorityAction.APPROVE_SUBMITTAL,),
                effective_from=date(2026, 1, 1),
            ),
            AuthorityEntry(
                person=rep,
                role=Role.OWNER_REPRESENTATIVE,
                package_types=tuple(t for t in PackageType if t is not PackageType.OTHER),
                actions=(AuthorityAction.RELEASE_TO_MANUFACTURE, AuthorityAction.EARLY_RELEASE),
                max_value=Decimal(2_000_000),
                effective_from=date(2026, 1, 1),
                effective_to=date(2027, 6, 30),
            ),
        ],
    )


def _delegation(world: World, case: DelegationCase) -> Delegation:
    project = world.project("ALPHA")
    engineer = world.organization(project.engineer_id)
    eors = world.people_at(engineer.id, Role.ENGINEER_OF_RECORD)
    return delegation_for_case(
        case,
        reference=f"DEL-ALPHA-{case.value.upper().replace('_', '-')}",
        project_code=project.code,
        project_name=project.name,
        organization=engineer,
        delegator=eors[0],
        delegate=eors[1],
        role=Role.ENGINEER_OF_RECORD,
        act_date=ACT,
        act_package_type=PackageType.SWITCHGEAR,
        act_value=VALUE,
    )


def test_authority_matrix_workbook_reads_back(world: World) -> None:
    matrix = _matrix(world)
    workbook = load_workbook(io.BytesIO(render_authority_xlsx(matrix)))
    sheet = workbook["Authority matrix"]
    rows = [list(r) for r in sheet.iter_rows(values_only=True)]
    header_index = next(i for i, r in enumerate(rows) if r[0] == "Name")
    body = rows[header_index + 1 :]
    assert [r[0] for r in body] == [e.person.name for e in matrix.entries]
    eor, rep = body
    assert eor[3] == "switchgear, transformer"
    assert eor[4] == "Y"
    assert eor[8] == "No limit"
    assert eor[10] == "Until revoked"
    assert rep[5] == "Y"
    assert rep[6] == "Y"
    assert rep[8] == 2_000_000
    assert cast(datetime, rep[10]).date() == date(2027, 6, 30)
    assert "SYNTHETIC" in str(rows[3][0])


def test_authority_matrix_workbook_is_deterministic(world: World) -> None:
    matrix = _matrix(world)
    assert render_authority_xlsx(matrix) == render_authority_xlsx(matrix)


def test_workbook_modified_time_is_pinned_to_the_issue_date(world: World) -> None:
    # openpyxl stamps the save time as "modified"; the bytes must not depend on it.
    data = render_authority_xlsx(_matrix(world))
    core = zipfile.ZipFile(io.BytesIO(data)).read("docProps/core.xml").decode()
    created = re.search(r"<dcterms:created [^>]*>([^<]*)<", core)
    modified = re.search(r"<dcterms:modified [^>]*>([^<]*)<", core)
    assert created is not None
    assert modified is not None
    assert modified.group(1) == created.group(1)


def test_cases_place_the_act_where_intended(world: World) -> None:
    valid = _delegation(world, DelegationCase.VALID)
    assert valid.valid_from <= ACT <= valid.valid_to
    assert PackageType.SWITCHGEAR in valid.package_types
    assert valid.max_value is not None
    assert valid.max_value >= VALUE

    expired = _delegation(world, DelegationCase.EXPIRED)
    assert expired.valid_to == date(2026, 8, 20)

    future = _delegation(world, DelegationCase.FUTURE_DATED)
    assert future.valid_from == date(2026, 8, 22)
    assert future.issued < ACT

    out_of_scope = _delegation(world, DelegationCase.OUT_OF_SCOPE)
    assert PackageType.SWITCHGEAR not in out_of_scope.package_types
    assert out_of_scope.valid_from <= ACT <= out_of_scope.valid_to

    over_value = _delegation(world, DelegationCase.OVER_VALUE)
    assert over_value.max_value is not None
    assert over_value.max_value < VALUE


@pytest.mark.parametrize("case", list(DelegationCase))
def test_delegation_letter_states_scope_and_dates(world: World, case: DelegationCase) -> None:
    delegation = _delegation(world, case)
    page = pdf_text(render_delegation_pdf(delegation))
    assert "DELEGATION OF AUTHORITY" in page
    assert delegation.delegator.name in page
    assert delegation.delegate.name in page
    assert f"{delegation.valid_to:%B} {delegation.valid_to.day}, {delegation.valid_to.year}" in page
    for package_type in delegation.package_types:
        assert package_type.value in page
    if delegation.max_value is not None:
        assert f"USD {delegation.max_value:,.0f}" in page


@pytest.mark.parametrize("case", list(DelegationCase))
def test_delegation_email_parses_with_the_standard_library(
    world: World, case: DelegationCase
) -> None:
    delegation = _delegation(world, case)
    pm = world.people_at(world.project("ALPHA").contractor_id, Role.PROJECT_MANAGER)[0]
    raw = render_delegation_eml(delegation, (pm,), zone="Asia/Kolkata")
    message = email.message_from_bytes(raw, policy=policy.default)
    assert message["X-Synthetic-Data"] == "true"
    assert delegation.delegator.email in str(message["From"])
    assert pm.email in str(message["To"])
    assert message["Date"].datetime.utcoffset().total_seconds() == 5.5 * 3600
    body = cast(Any, message.get_body(preferencelist=("plain",))).get_content()
    assert delegation.reference in body
    assert f"{delegation.valid_from:%B} {delegation.valid_from.day}" in body
    assert "SYNTHETIC MESSAGE" in body
    assert raw == render_delegation_eml(delegation, (pm,), zone="Asia/Kolkata")


def test_delegation_dates_must_be_ordered(world: World) -> None:
    valid = _delegation(world, DelegationCase.VALID)
    with pytest.raises(ValueError, match="before valid_from"):
        Delegation.model_validate(
            {**valid.model_dump(), "valid_to": valid.valid_from.replace(day=1)}
        )
