"""The bundled catalogs load, and together they cover every attribute in SPEC §4.3."""

import pytest

from releasegate_core.catalog import (
    ComparisonMode,
    ValueKind,
    available_catalogs,
    load_catalog,
)
from releasegate_core.enums import PackageType

CATALOGED = [t for t in PackageType if t is not PackageType.OTHER]


def test_every_equipment_type_has_a_catalog() -> None:
    assert sorted(available_catalogs()) == sorted(CATALOGED)


@pytest.mark.parametrize("package_type", CATALOGED)
def test_catalog_loads_and_has_critical_and_non_critical_attributes(
    package_type: PackageType,
) -> None:
    catalog = load_catalog(package_type)
    assert catalog.package_type is package_type
    assert catalog.critical(), "every catalog needs release-critical attributes"
    assert any(not a.release_critical for a in catalog.attributes), (
        "a non-critical attribute is needed for post-approval non-critical changes (SPEC §18.2)"
    )


SPEC_43_ATTRIBUTES: list[tuple[str, PackageType, str, ValueKind]] = [
    ("voltage and system type", PackageType.SWITCHGEAR, "system_voltage", ValueKind.VOLTAGE_SYSTEM),
    ("voltage and system type", PackageType.SWITCHGEAR, "phase_wire", ValueKind.PHASE_WIRE),
    ("bus ampacity", PackageType.SWITCHGEAR, "main_bus_ampacity", ValueKind.CURRENT),
    ("bus material", PackageType.SWITCHGEAR, "bus_material", ValueKind.MATERIAL),
    ("kAIC", PackageType.SWITCHGEAR, "interrupting_rating", ValueKind.INTERRUPTING),
    ("SCCR", PackageType.SWITCHGEAR, "sccr", ValueKind.SCCR),
    ("breaker frame", PackageType.SWITCHGEAR, "main_breaker_frame", ValueKind.BREAKER_FRAME),
    ("breaker trip", PackageType.SWITCHGEAR, "main_breaker_trip", ValueKind.BREAKER_TRIP),
    ("breaker types", PackageType.SWITCHGEAR, "breaker_type", ValueKind.ENUM),
    ("number of sections", PackageType.SWITCHGEAR, "number_of_sections", ValueKind.INTEGER),
    ("section layout", PackageType.SWITCHGEAR, "section_layout", ValueKind.TEXT),
    ("enclosure (NEMA)", PackageType.SWITCHGEAR, "enclosure", ValueKind.NEMA),
    ("metering", PackageType.SWITCHGEAR, "metering", ValueKind.TEXT),
    ("controls", PackageType.SWITCHGEAR, "controls", ValueKind.TEXT),
    ("transformer kVA", PackageType.TRANSFORMER, "kva_rating", ValueKind.APPARENT_POWER),
    ("impedance", PackageType.TRANSFORMER, "impedance", ValueKind.PERCENT),
    ("winding configuration", PackageType.TRANSFORMER, "winding_configuration", ValueKind.WINDING),
    ("UL 891 / UL 1558", PackageType.SWITCHGEAR, "ul_standard", ValueKind.STANDARDS),
    ("UL 1066 and others", PackageType.TRANSFORMER, "ul_standard", ValueKind.STANDARDS),
    ("finish", PackageType.SWITCHGEAR, "finish", ValueKind.TEXT),
]


@pytest.mark.parametrize(
    ("concept", "package_type", "key", "kind"),
    SPEC_43_ATTRIBUTES,
    ids=[f"{c}-{k}" for c, _, k, _ in SPEC_43_ATTRIBUTES],
)
def test_spec_attribute_is_cataloged_as_release_critical(
    concept: str, package_type: PackageType, key: str, kind: ValueKind
) -> None:
    attribute = load_catalog(package_type).get(key)
    assert attribute.kind is kind, concept
    assert attribute.release_critical, concept


@pytest.mark.parametrize("package_type", CATALOGED)
def test_short_circuit_ratings_are_never_exact_matches(package_type: PackageType) -> None:
    for attribute in load_catalog(package_type).attributes:
        if attribute.kind in {ValueKind.INTERRUPTING, ValueKind.SCCR, ValueKind.WITHSTAND}:
            assert attribute.mode is ComparisonMode.AT_LEAST, attribute.key


def test_transformer_impedance_uses_ieee_tolerance() -> None:
    impedance = load_catalog(PackageType.TRANSFORMER).get("impedance")
    assert impedance.mode is ComparisonMode.TOLERANCE
    assert impedance.tolerance is not None
    assert str(impedance.tolerance.relative_percent) == "7.5"


def test_label_lookup_finds_spec_example_labels() -> None:
    switchgear = load_catalog(PackageType.SWITCHGEAR)
    assert {a.key for a in switchgear.match_label("MAIN")} == {
        "main_breaker_frame",
        "main_breaker_trip",
    }
    assert [a.key for a in switchgear.match_label("SCCR")] == ["sccr"]
    assert [a.key for a in switchgear.match_label("kAIC")] == ["interrupting_rating"]
