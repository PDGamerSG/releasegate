from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from releasegate_core.enums import Role
from releasegate_synth.registry import (
    OrgKind,
    SyntheticOrganization,
    SyntheticPerson,
    SyntheticProject,
    World,
)


def _org(org_id: str, kind: OrgKind, **overrides: Any) -> SyntheticOrganization:
    fields: dict[str, Any] = {
        "id": org_id,
        "name": f"Larchmere {kind.value.title()}",
        "kind": kind,
        "domain": f"{org_id}.example",
        "city": "Castlewick",
    }
    fields.update(overrides)
    return SyntheticOrganization(**fields)


def _person(**overrides: Any) -> SyntheticPerson:
    fields: dict[str, Any] = {
        "id": "person-0",
        "name": "Orla Pemberton",
        "role": Role.ENGINEER_OF_RECORD,
        "title": "Engineer of Record",
        "organization_id": "eng-0",
        "email": "o.pemberton@eng-0.example",
    }
    fields.update(overrides)
    return SyntheticPerson(**fields)


def _project(**overrides: Any) -> SyntheticProject:
    fields: dict[str, Any] = {
        "id": "project-alpha",
        "code": "ALPHA",
        "name": "Project Alpha (synthetic)",
        "site": "Building A1",
        "owner_id": "own-0",
        "contractor_id": "gc-0",
        "engineer_id": "eng-0",
    }
    fields.update(overrides)
    return SyntheticProject(**fields)


def _world(**overrides: Any) -> World:
    fields: dict[str, Any] = {
        "seed": 1,
        "organizations": [
            _org("own-0", OrgKind.OWNER),
            _org("gc-0", OrgKind.CONTRACTOR),
            _org("eng-0", OrgKind.ENGINEER),
        ],
        "people": [_person()],
        "projects": [_project()],
    }
    fields.update(overrides)
    return World(**fields)


def test_every_entity_is_marked_synthetic() -> None:
    world = _world()
    assert world.synthetic is True
    assert all(o.synthetic for o in world.organizations)
    assert all(p.synthetic for p in world.people)
    assert all(p.synthetic for p in world.projects)
    assert world.model_dump()["people"][0]["synthetic"] is True


def test_synthetic_flag_cannot_be_turned_off() -> None:
    with pytest.raises(ValidationError):
        _person(synthetic=False)


@pytest.mark.parametrize(
    "email",
    ["o.pemberton@eng-0.com", "o.pemberton@gmail.com", "Orla Pemberton", "o@eng-0.example.com"],
)
def test_email_must_use_the_reserved_example_domain(email: str) -> None:
    with pytest.raises(ValidationError):
        _person(email=email)


def test_domain_must_use_the_reserved_example_domain() -> None:
    with pytest.raises(ValidationError):
        _org("gc-0", OrgKind.CONTRACTOR, domain="gc-0.com")


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        _person(phone="+1 555 0100")


def test_models_are_frozen() -> None:
    person = _person()
    with pytest.raises(ValidationError):
        person.name = "Someone Else"  # type: ignore[misc]


def test_world_rejects_a_person_at_an_unknown_organization() -> None:
    with pytest.raises(ValidationError, match="unknown"):
        _world(people=[_person(organization_id="nowhere")])


def test_world_rejects_a_project_whose_owner_is_not_an_owner() -> None:
    with pytest.raises(ValidationError, match="not a known owner"):
        _world(projects=[_project(owner_id="gc-0")])


def test_world_rejects_duplicate_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate person"):
        _world(people=[_person(), _person()])


def test_lookups() -> None:
    world = _world()
    assert world.project("ALPHA").engineer_id == "eng-0"
    assert world.organization("gc-0").kind is OrgKind.CONTRACTOR
    assert [p.name for p in world.people_at("eng-0", Role.ENGINEER_OF_RECORD)] == ["Orla Pemberton"]
    assert world.people_at("eng-0", Role.BUYER) == []
    with pytest.raises(KeyError):
        world.project("OMEGA")
    assert "Orla Pemberton" in world.names()
