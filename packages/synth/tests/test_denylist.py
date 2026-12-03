from __future__ import annotations

import pytest
from pydantic import ValidationError

from releasegate_core.enums import Role
from releasegate_synth.denylist import (
    DENY_LIST,
    RealNameError,
    assert_not_real,
    is_real,
    real_names_in,
)
from releasegate_synth.registry import OrgKind, SyntheticOrganization, SyntheticPerson
from releasegate_synth.world import CITIES, FIRST_NAMES, LAST_NAMES, ORG_SUFFIXES, PLACE_WORDS


@pytest.mark.parametrize(
    "name",
    [
        "Eaton",
        "EATON Corporation",
        "Schneider Electric SE",
        "ABB Power Grids",
        "GE Vernova",
        "Square D",
        "SquareD",
        "Square-D switchboards",
        "Black & Veatch",
        "Black and Veatch",
        "M.C. Dean",
        "Whiting-Turner Contracting",
        "Kohler Power",
        "Larchmere Siemens Works",
        "Equinix",
        "Kaya Power Works",
    ],
)
def test_real_names_are_caught(name: str) -> None:
    assert is_real(name)
    with pytest.raises(RealNameError):
        assert_not_real(name)


@pytest.mark.parametrize(
    "name",
    [
        "Abbotsford Switchgear Works",
        "Geneva Builders",
        "Mortonsville Power Equipment",
        "Larchmere Transformer Works",
        "Turnerville Constructors",
        "Metal Clad Switchgear",
    ],
)
def test_lookalike_words_are_not_flagged(name: str) -> None:
    assert real_names_in(name) == []


def test_match_reports_every_hit() -> None:
    assert real_names_in("Siemens and Eaton joint venture") == ["Eaton", "Siemens"]


def test_word_lists_contain_no_real_names() -> None:
    words = [*PLACE_WORDS, *FIRST_NAMES, *LAST_NAMES, *CITIES]
    words += [suffix for suffixes in ORG_SUFFIXES.values() for suffix in suffixes]
    assert [w for w in words if is_real(w)] == []


def test_deny_list_has_no_duplicates() -> None:
    assert len(set(DENY_LIST)) == len(DENY_LIST)


def test_registry_rejects_a_real_organization_name() -> None:
    with pytest.raises(ValidationError, match="deny-list"):
        SyntheticOrganization(
            id="mfr-0",
            name="Siemens Switchgear Works",
            kind=OrgKind.MANUFACTURER,
            domain="larchmere.example",
            city="Castlewick",
        )


def test_registry_rejects_a_real_domain() -> None:
    with pytest.raises(ValidationError, match="deny-list"):
        SyntheticOrganization(
            id="mfr-0",
            name="Larchmere Switchgear Works",
            kind=OrgKind.MANUFACTURER,
            domain="eaton.example",
            city="Castlewick",
        )


def test_registry_rejects_a_person_named_like_a_real_company() -> None:
    with pytest.raises(ValidationError, match="deny-list"):
        SyntheticPerson(
            id="person-0",
            name="Mira Kohler",
            role=Role.SUPPLIER,
            title="Sales Engineer",
            organization_id="mfr-0",
            email="m.kohler@larchmere.example",
        )
