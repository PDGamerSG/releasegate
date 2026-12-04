"""Generate the synthetic world from a seed.

Names are composed from neutral word lists, rejected if they match the deny-list of real
companies, and never reused within one world. The generator draws every random choice from
one ``random.Random(seed)``, so the same seed always gives the same world.
"""

from __future__ import annotations

import argparse
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from releasegate_core.enums import Role
from releasegate_core.snapshot import snapshot_hash
from releasegate_synth.denylist import is_real
from releasegate_synth.registry import (
    SYNTHETIC_TLD,
    OrgKind,
    SyntheticOrganization,
    SyntheticPerson,
    SyntheticProject,
    World,
)

DEFAULT_SEED = 20261206
"""The seed behind the committed synthetic projects."""

PLACE_WORDS: tuple[str, ...] = (
    "Aldermoor",
    "Brackenfield",
    "Corriebank",
    "Dunmarrow",
    "Elstow",
    "Fernhallow",
    "Glenwarrick",
    "Harrowgate",
    "Inchcairn",
    "Juniper Vale",
    "Kestrel Ridge",
    "Larchmere",
    "Mossgiel",
    "Netherby",
    "Oakhaven",
    "Pennerley",
    "Quillmoor",
    "Rowanbrae",
    "Saltmarsh",
    "Thornbury Cross",
    "Upperfold",
    "Varrowby",
    "Wrenfield",
    "Yarrowdale",
)

ORG_SUFFIXES: dict[OrgKind, tuple[str, ...]] = {
    OrgKind.MANUFACTURER: (
        "Switchgear Works",
        "Transformer Works",
        "Power Equipment",
        "Electrical Manufacturing",
        "Generator Systems",
        "Critical Power",
        "Energy Apparatus",
    ),
    OrgKind.CONTRACTOR: (
        "Builders",
        "Constructors",
        "Electrical Contractors",
        "Delivery Group",
    ),
    OrgKind.OWNER: (
        "Campus Holdings",
        "Digital Infrastructure",
        "Data Park Partners",
    ),
    OrgKind.ENGINEER: (
        "Consulting Engineers",
        "Engineering Partners",
        "Design Engineers",
    ),
}

ID_PREFIX: dict[OrgKind, str] = {
    OrgKind.MANUFACTURER: "mfr",
    OrgKind.CONTRACTOR: "gc",
    OrgKind.OWNER: "own",
    OrgKind.ENGINEER: "eng",
}

FIRST_NAMES: tuple[str, ...] = (
    "Aditi",
    "Bram",
    "Carys",
    "Dev",
    "Elin",
    "Farah",
    "Gideon",
    "Hana",
    "Ilan",
    "Jovana",
    "Kofi",
    "Lior",
    "Mira",
    "Nikhil",
    "Orla",
    "Pavel",
    "Quinn",
    "Rhea",
    "Soren",
    "Tamsin",
    "Uma",
    "Vikram",
    "Wren",
    "Ximena",
    "Yusuf",
    "Zara",
)

LAST_NAMES: tuple[str, ...] = (
    "Achterberg",
    "Brightwater",
    "Calloway",
    "Deverell",
    "Eskildsen",
    "Fairbrook",
    "Galbraith",
    "Hollingsworth",
    "Iyengar",
    "Jaramillo",
    "Kowalczyk",
    "Lindqvist",
    "Marchetti",
    "Nakashima",
    "Okonkwo",
    "Pemberton",
    "Quaresma",
    "Ravindran",
    "Szymanski",
    "Thornquist",
    "Ugarte",
    "Vasquez",
    "Whitlock",
    "Yardley",
    "Zielinski",
)

CITIES: tuple[str, ...] = (
    "Port Ellery",
    "New Hallam",
    "Castlewick",
    "Marrowfield",
    "Easton Vale",
    "Silverbourne",
    "Lowmoor",
    "Redcastle Junction",
)

ROLE_TITLES: dict[Role, str] = {
    Role.BUYER: "Buyer",
    Role.PROCUREMENT_MANAGER: "Procurement Manager",
    Role.PROJECT_ENGINEER: "Project Engineer",
    Role.ENGINEER_OF_RECORD: "Engineer of Record",
    Role.PROJECT_MANAGER: "Project Manager",
    Role.OWNER_REPRESENTATIVE: "Owner's Representative",
    Role.SUPPLIER: "Sales Engineer",
    Role.CONTRACTS_MANAGER: "Contracts Manager",
    Role.DOCUMENT_CONTROLLER: "Document Controller",
    Role.SCHEDULER: "Planner and Scheduler",
}


@dataclass(frozen=True)
class ProjectSpec:
    code: str
    name: str
    site: str


PROJECTS: tuple[ProjectSpec, ...] = (
    ProjectSpec(
        "ALPHA",
        "Project Alpha, 96 MW data center campus (synthetic)",
        "Building A1, Fernhallow Data Park",
    ),
    ProjectSpec(
        "BETA",
        "Project Beta, colocation hall expansion (synthetic)",
        "Hall 4, Marrowfield Colocation Site",
    ),
    ProjectSpec(
        "GAMMA",
        "Project Gamma, owner-furnished critical power (synthetic)",
        "Plot 9, Lowmoor Campus",
    ),
    ProjectSpec(
        "DELTA",
        "Project Delta, adversarial case catalog in native documents (synthetic)",
        "Substation yard 2, Thistlecombe Logistics Park",
    ),
    ProjectSpec(
        "EPSILON",
        "Project Epsilon, adversarial case catalog in scans and faxes (synthetic)",
        "Block C, Wrenholt Technology Estate",
    ),
    ProjectSpec(
        "ZETA",
        "Project Zeta, adversarial case catalog in photos and emails (synthetic)",
        "Energy centre, Quillfield Research Campus",
    ),
)
"""Project names match the ``project_name`` of the policies in ``policies/``. Alpha, Beta
and Gamma are the demonstration projects. Delta, Epsilon and Zeta hold the adversarial case
catalog of SPEC §18, one project per family of document formats. They come last so that
adding them left the earlier projects' parties unchanged."""

STAFF: dict[OrgKind, tuple[Role, ...]] = {
    OrgKind.MANUFACTURER: (Role.SUPPLIER, Role.SUPPLIER),
    OrgKind.OWNER: (Role.OWNER_REPRESENTATIVE, Role.OWNER_REPRESENTATIVE, Role.PROJECT_MANAGER),
    OrgKind.ENGINEER: (Role.ENGINEER_OF_RECORD, Role.ENGINEER_OF_RECORD, Role.PROJECT_ENGINEER),
    OrgKind.CONTRACTOR: (
        Role.BUYER,
        Role.PROCUREMENT_MANAGER,
        Role.PROJECT_MANAGER,
        Role.PROJECT_ENGINEER,
        Role.CONTRACTS_MANAGER,
        Role.DOCUMENT_CONTROLLER,
        Role.SCHEDULER,
    ),
}
"""Roles employed by each kind of organization. Two of some roles, so authority and
delegation scenarios have a second signer to choose from."""


class NameSpaceExhaustedError(RuntimeError):
    """Raised when no unused, fictional name is left in a word list."""


class _Names:
    """Draws names that are unused in this world and not on the deny-list."""

    MAX_ATTEMPTS = 1000

    def __init__(self, rng: random.Random) -> None:
        self._rng = rng
        self._used: set[str] = set()

    def draw(self, compose: Callable[[random.Random], str]) -> str:
        for _ in range(self.MAX_ATTEMPTS):
            name = compose(self._rng)
            if name not in self._used and not is_real(name):
                self._used.add(name)
                return name
        raise NameSpaceExhaustedError("no unused fictional name left")


def _slug(name: str) -> str:
    return "-".join("".join(ch for ch in part if ch.isalnum()) for part in name.lower().split())


class _WorldBuilder:
    def __init__(self, seed: int) -> None:
        self.seed = seed
        self.rng = random.Random(seed)
        self.names = _Names(self.rng)
        self.organizations: list[SyntheticOrganization] = []
        self.people: list[SyntheticPerson] = []
        self._counts: dict[OrgKind, int] = {}

    def organization(self, kind: OrgKind) -> SyntheticOrganization:
        suffixes = ORG_SUFFIXES[kind]
        name = self.names.draw(lambda rng: f"{rng.choice(PLACE_WORDS)} {rng.choice(suffixes)}")
        number = self._counts.get(kind, 0)
        self._counts[kind] = number + 1
        org = SyntheticOrganization(
            id=f"{ID_PREFIX[kind]}-{number}",
            name=name,
            kind=kind,
            domain=f"{_slug(name)}{SYNTHETIC_TLD}",
            city=self.rng.choice(CITIES),
        )
        self.organizations.append(org)
        for role in STAFF[kind]:
            self.person(role, org)
        return org

    def person(self, role: Role, org: SyntheticOrganization) -> SyntheticPerson:
        name = self.names.draw(lambda rng: f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}")
        first, last = name.split(" ", 1)
        person = SyntheticPerson(
            id=f"person-{len(self.people)}",
            name=name,
            role=role,
            title=ROLE_TITLES[role],
            organization_id=org.id,
            email=f"{first[0].lower()}.{_slug(last).replace('-', '')}@{org.domain}",
        )
        self.people.append(person)
        return person


def generate_world(seed: int = DEFAULT_SEED, manufacturers: int = 8) -> World:
    """Build every fictional organization, person and project for one seed."""
    if manufacturers < 1:
        raise ValueError("a world needs at least one manufacturer")
    builder = _WorldBuilder(seed)
    for _ in range(manufacturers):
        builder.organization(OrgKind.MANUFACTURER)
    projects: list[SyntheticProject] = []
    for spec in PROJECTS:
        owner = builder.organization(OrgKind.OWNER)
        contractor = builder.organization(OrgKind.CONTRACTOR)
        engineer = builder.organization(OrgKind.ENGINEER)
        projects.append(
            SyntheticProject(
                id=f"project-{spec.code.lower()}",
                code=spec.code,
                name=spec.name,
                site=spec.site,
                owner_id=owner.id,
                contractor_id=contractor.id,
                engineer_id=engineer.id,
            )
        )
    return World(
        seed=seed,
        organizations=builder.organizations,
        people=builder.people,
        projects=projects,
    )


def world_fingerprint(world: World) -> str:
    """sha256 of the world's canonical JSON. Equal fingerprints mean identical worlds."""
    return snapshot_hash(world)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print the synthetic world for a seed as JSON.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--manufacturers", type=int, default=8)
    parser.add_argument("--out", type=Path, help="write to this file instead of stdout")
    args = parser.parse_args(argv)
    world = generate_world(args.seed, args.manufacturers)
    text = world.model_dump_json(indent=2) + "\n"
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
