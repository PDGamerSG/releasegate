from __future__ import annotations

from collections import Counter

import pytest

from releasegate_core.enums import Role
from releasegate_synth.denylist import is_real
from releasegate_synth.registry import OrgKind, World
from releasegate_synth.world import PROJECTS, STAFF, generate_world


@pytest.fixture(scope="module")
def world() -> World:
    return generate_world()


def test_world_has_the_policy_projects(world: World) -> None:
    assert [p.code for p in world.projects] == [
        "ALPHA",
        "BETA",
        "GAMMA",
        "DELTA",
        "EPSILON",
        "ZETA",
    ]
    assert [p.name for p in world.projects] == [spec.name for spec in PROJECTS]


def test_every_project_has_its_own_owner_contractor_and_engineer(world: World) -> None:
    parties = [(p.owner_id, p.contractor_id, p.engineer_id) for p in world.projects]
    flat = [org_id for trio in parties for org_id in trio]
    assert len(set(flat)) == len(flat)


def test_manufacturer_count() -> None:
    assert len(generate_world(manufacturers=3).manufacturers()) == 3
    with pytest.raises(ValueError, match="at least one"):
        generate_world(manufacturers=0)


def test_every_organization_is_staffed_with_its_roles(world: World) -> None:
    for org in world.organizations:
        roles = Counter(p.role for p in world.people_at(org.id))
        assert roles == Counter(STAFF[org.kind]), org.id


def test_each_project_has_two_engineers_of_record_and_two_owner_reps(world: World) -> None:
    for project in world.projects:
        assert len(world.people_at(project.engineer_id, Role.ENGINEER_OF_RECORD)) == 2
        assert len(world.people_at(project.owner_id, Role.OWNER_REPRESENTATIVE)) == 2
        assert len(world.people_at(project.contractor_id, Role.BUYER)) == 1


def test_names_are_unique_and_fictional(world: World) -> None:
    names = world.names()
    assert len(set(names)) == len(names)
    assert [n for n in names if is_real(n)] == []


def test_emails_live_at_the_organization_domain(world: World) -> None:
    for person in world.people:
        domain = world.organization(person.organization_id).domain
        assert person.email.endswith(f"@{domain}")
        assert domain.endswith(".example")


def test_manufacturers_are_listed_first_with_stable_ids(world: World) -> None:
    makers = world.manufacturers()
    assert [m.id for m in makers] == [f"mfr-{i}" for i in range(len(makers))]
    assert all(m.kind is OrgKind.MANUFACTURER for m in makers)
