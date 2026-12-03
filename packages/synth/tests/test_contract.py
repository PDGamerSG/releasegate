from __future__ import annotations

from datetime import date

import pytest

from releasegate_core.enums import DocType, PackageType, Role
from releasegate_synth.documents.contract import (
    FAR_52_236_21,
    Addendum,
    ClauseKind,
    ContractExcerpt,
    deviation_clause,
    early_release_clause,
    precedence_clause,
    render_addendum_pdf,
    render_contract_pdf,
    shop_drawing_clause,
)
from releasegate_synth.documents.po import AttributeValue
from releasegate_synth.registry import World

from .conftest import pdf_text

ORDER = [DocType.CONTRACT, DocType.ADDENDUM, DocType.PURCHASE_ORDER, DocType.SUBMITTAL]


def _excerpt(world: World, *, allowed: bool = True, variant: int = 0) -> ContractExcerpt:
    project = world.project("ALPHA")
    return ContractExcerpt(
        contract_number="ALPHA-EPC-001",
        title="Agreement for electrical works (synthetic)",
        project_code=project.code,
        project_name=project.name,
        owner=world.organization(project.owner_id),
        contractor=world.organization(project.contractor_id),
        effective=date(2026, 2, 2),
        clauses=[
            precedence_clause(ORDER, "3.1", variant),
            shop_drawing_clause("6.2", Role.ENGINEER_OF_RECORD, variant),
            deviation_clause("6.3", variant),
            early_release_clause("6.7", allowed, variant=variant),
        ],
    )


@pytest.mark.parametrize("variant", [0, 1])
def test_contract_excerpt_has_every_release_clause(world: World, variant: int) -> None:
    excerpt = _excerpt(world, variant=variant)
    page = pdf_text(render_contract_pdf(excerpt))
    assert "EXCERPT FROM CONTRACT ALPHA-EPC-001" in page
    assert {c.kind for c in excerpt.clauses} == {
        ClauseKind.PRECEDENCE,
        ClauseKind.SHOP_DRAWINGS,
        ClauseKind.DEVIATIONS,
        ClauseKind.EARLY_RELEASE,
    }
    for clause in excerpt.clauses:
        assert f"Article {clause.number} {clause.title}" in page
        assert clause.text in page
    assert "FAR 52.236-21" in page


def test_precedence_lists_documents_in_order(world: World) -> None:
    text = precedence_clause(ORDER, "3.1").text
    positions = [text.index(word) for word in ("this Agreement", "Addenda", "Purchase Order")]
    assert positions == sorted(positions)
    assert "(d) approved Shop Drawings and Submittals" in text


def test_early_release_allowed_and_forbidden() -> None:
    allowed = early_release_clause("6.7", allowed=True)
    assert "Owner's Representative" in allowed.text
    assert "scope" in allowed.text
    forbidden = early_release_clause("6.7", allowed=False)
    assert "not permitted" in forbidden.text


def test_shop_drawing_clause_names_the_approver_and_source() -> None:
    clause = shop_drawing_clause("6.2", Role.ENGINEER_OF_RECORD)
    assert "Engineer of Record" in clause.text
    assert clause.source is not None
    assert FAR_52_236_21 in clause.source


def test_addendum_states_the_changed_requirement(world: World) -> None:
    project = world.project("ALPHA")
    engineer = world.organization(project.engineer_id)
    addendum = Addendum(
        number=3,
        contract_number="ALPHA-EPC-001",
        project_name=project.name,
        issued=date(2026, 9, 9),
        issuer=engineer,
        signed_by=world.people_at(engineer.id, Role.ENGINEER_OF_RECORD)[0],
        package_tag="SWGR-A",
        package_type=PackageType.SWITCHGEAR,
        changes=[AttributeValue(key="interrupting_rating", value="100 kAIC")],
        narrative="Utility fault current study revised.",
    )
    page = pdf_text(render_addendum_pdf(addendum))
    assert "ADDENDUM NO. 3" in page
    assert "Interrupting rating 100 kAIC" in page
    assert "Issued September 9, 2026" in page
    assert "this addendum governs" in page


def test_contract_rendering_is_deterministic(world: World) -> None:
    excerpt = _excerpt(world)
    assert render_contract_pdf(excerpt) == render_contract_pdf(excerpt)
