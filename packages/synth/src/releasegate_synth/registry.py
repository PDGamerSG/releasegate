"""Registry models for the synthetic world: organizations, people and projects.

Every entity is fictional and carries ``synthetic: true`` (SPEC §19 rule 5). People appear
only as a role plus a fictional name. Email addresses and web domains use the reserved
``.example`` top-level domain (RFC 2606), so no generated address can reach a real mailbox.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from releasegate_core.enums import Role
from releasegate_synth.denylist import assert_not_real

SYNTHETIC_TLD = ".example"

Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]*$")]


def _fictional(value: str) -> str:
    assert_not_real(value)
    return value


FictionalName = Annotated[str, Field(min_length=3), AfterValidator(_fictional)]
"""A name checked against the deny-list of real companies."""


class OrgKind(StrEnum):
    MANUFACTURER = "manufacturer"
    CONTRACTOR = "contractor"
    OWNER = "owner"
    ENGINEER = "engineer"


class _Synthetic(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    synthetic: Literal[True] = True
    """Always true. A model that could hold real data does not exist in this package."""


class SyntheticOrganization(_Synthetic):
    id: Slug
    name: FictionalName
    kind: OrgKind
    domain: Annotated[str, Field(pattern=r"^[a-z0-9-]+\.example$"), AfterValidator(_fictional)]
    city: FictionalName


class SyntheticPerson(_Synthetic):
    id: Slug
    name: FictionalName
    role: Role
    title: Annotated[str, Field(min_length=1)]
    organization_id: Slug
    email: Annotated[
        str, Field(pattern=r"^[a-z0-9.]+@[a-z0-9-]+\.example$"), AfterValidator(_fictional)
    ]


class SyntheticProject(_Synthetic):
    id: Slug
    code: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9]*$")]
    """Matches the ``project_id`` of the project's policy file."""
    name: FictionalName
    site: FictionalName
    owner_id: Slug
    contractor_id: Slug
    engineer_id: Slug


class World(_Synthetic):
    """Every fictional organization, person and project generated from one seed."""

    seed: int
    organizations: list[SyntheticOrganization]
    people: list[SyntheticPerson]
    projects: list[SyntheticProject]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        org_ids = [o.id for o in self.organizations]
        person_ids = [p.id for p in self.people]
        codes = [p.code for p in self.projects]
        for label, values in (
            ("organization", org_ids),
            ("person", person_ids),
            ("project", codes),
        ):
            if len(set(values)) != len(values):
                raise ValueError(f"duplicate {label} ids")
        known = set(org_ids)
        for person in self.people:
            if person.organization_id not in known:
                raise ValueError(f"{person.id} belongs to unknown {person.organization_id}")
        kinds = {o.id: o.kind for o in self.organizations}
        for project in self.projects:
            expected = (
                (project.owner_id, OrgKind.OWNER),
                (project.contractor_id, OrgKind.CONTRACTOR),
                (project.engineer_id, OrgKind.ENGINEER),
            )
            for org_id, kind in expected:
                if kinds.get(org_id) is not kind:
                    raise ValueError(f"{project.code}: {org_id} is not a known {kind.value}")
        return self

    def organization(self, org_id: str) -> SyntheticOrganization:
        for organization in self.organizations:
            if organization.id == org_id:
                return organization
        raise KeyError(org_id)

    def project(self, code: str) -> SyntheticProject:
        for project in self.projects:
            if project.code == code:
                return project
        raise KeyError(code)

    def manufacturers(self) -> list[SyntheticOrganization]:
        return [o for o in self.organizations if o.kind is OrgKind.MANUFACTURER]

    def people_at(self, org_id: str, role: Role | None = None) -> list[SyntheticPerson]:
        return [
            p
            for p in self.people
            if p.organization_id == org_id and (role is None or p.role is role)
        ]

    def names(self) -> list[str]:
        """Every generated name, for deny-list and uniqueness checks."""
        return [
            *(o.name for o in self.organizations),
            *(p.name for p in self.people),
            *(p.name for p in self.projects),
        ]
