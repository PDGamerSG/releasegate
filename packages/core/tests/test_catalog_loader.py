from pathlib import Path
from textwrap import dedent

import pytest

from releasegate_core.catalog import (
    CatalogError,
    ComparisonMode,
    ValueKind,
    load_catalog_file,
    normalize_label,
)
from releasegate_core.enums import PackageType

VALID = """
package_type: switchgear
version: 1
description: test
attributes:
  - key: main_breaker_frame
    label: Main breaker frame
    kind: breaker_frame
    release_critical: true
    synonyms: [main breaker]
  - key: main_breaker_trip
    label: Main breaker trip
    kind: breaker_trip
    release_critical: true
    synonyms: [main breaker]
  - key: interrupting_rating
    label: Interrupting rating
    kind: interrupting
    mode: at_least
    release_critical: true
    synonyms: [kAIC]
  - key: impedance
    label: Impedance
    kind: percent
    mode: tolerance
    tolerance: {relative_percent: 7.5}
    release_critical: true
    synonyms: ["%Z"]
  - key: breaker_type
    label: Breaker type
    kind: enum
    release_critical: true
    synonyms: [mounting]
    enum_values:
      drawout: [draw-out, withdrawable]
      fixed: [stationary]
  - key: ship_to
    label: Ship to
    kind: text
    release_critical: false
    synonyms: [delivery address]
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "catalog.yaml"
    path.write_text(dedent(text))
    return path


def test_valid_catalog_loads(tmp_path: Path) -> None:
    catalog = load_catalog_file(write(tmp_path, VALID))
    assert catalog.package_type is PackageType.SWITCHGEAR
    assert catalog.get("interrupting_rating").mode is ComparisonMode.AT_LEAST
    assert [a.key for a in catalog.critical()] == [
        "main_breaker_frame",
        "main_breaker_trip",
        "interrupting_rating",
        "impedance",
        "breaker_type",
    ]


def test_shared_label_maps_to_attributes_of_different_kinds(tmp_path: Path) -> None:
    catalog = load_catalog_file(write(tmp_path, VALID))
    kinds = {a.kind for a in catalog.match_label("MAIN BREAKER:")}
    assert kinds == {ValueKind.BREAKER_FRAME, ValueKind.BREAKER_TRIP}
    assert [a.key for a in catalog.match_label("Delivery Address")] == ["ship_to"]
    assert catalog.match_label("colour") == []


def test_enum_wordings_map_to_canonical_values(tmp_path: Path) -> None:
    spec = load_catalog_file(write(tmp_path, VALID)).get("breaker_type")
    assert spec.canonical_enum("Draw-Out") == "drawout"
    assert spec.canonical_enum("STATIONARY") == "fixed"
    assert spec.canonical_enum("bolted") is None


def test_unknown_attribute_raises_key_error(tmp_path: Path) -> None:
    catalog = load_catalog_file(write(tmp_path, VALID))
    with pytest.raises(KeyError, match="voltage"):
        catalog.get("voltage")


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("mode: at_least", "mode: roughly", "mode"),
        ("kind: interrupting", "kind: vibes", "kind"),
        ("kind: text", "kind: text\n    mode: at_least", "needs a numeric kind"),
        ("tolerance: {relative_percent: 7.5}", "tolerance: {}", "exactly one"),
        ("    tolerance: {relative_percent: 7.5}\n", "", "tolerance is required"),
        ("      fixed: [stationary]\n", "", ""),
        ("version: 1", "version: 0", "version"),
        ("package_type: switchgear", "package_type: spaceship", "package_type"),
        ("synonyms: [kAIC]", "synonyms: []", "synonyms"),
        ("key: ship_to", "key: Ship To", "key"),
    ],
)
def test_invalid_catalogs_are_rejected(tmp_path: Path, old: str, new: str, message: str) -> None:
    text = dedent(VALID).replace(old, new, 1)
    if not message:
        text = text.replace("    enum_values:\n      drawout: [draw-out, withdrawable]\n", "")
        message = "enum_values are required"
    with pytest.raises(CatalogError, match=message):
        load_catalog_file(write(tmp_path, text))


def test_error_names_the_file(tmp_path: Path) -> None:
    path = write(tmp_path, VALID.replace("mode: at_least", "mode: roughly"))
    with pytest.raises(CatalogError, match=r"catalog\.yaml"):
        load_catalog_file(path)


def test_duplicate_keys_rejected(tmp_path: Path) -> None:
    text = VALID.replace("key: ship_to", "key: impedance")
    with pytest.raises(CatalogError, match="duplicate attribute keys: impedance"):
        load_catalog_file(write(tmp_path, text))


def test_same_label_on_same_kind_is_ambiguous(tmp_path: Path) -> None:
    text = VALID.replace("synonyms: [delivery address]", "synonyms: [mounting]").replace(
        "kind: text", "kind: enum\n    enum_values: {a: []}", 1
    )
    with pytest.raises(CatalogError, match="ambiguous"):
        load_catalog_file(write(tmp_path, text))


def test_invalid_yaml_is_reported(tmp_path: Path) -> None:
    with pytest.raises(CatalogError, match="invalid YAML"):
        load_catalog_file(write(tmp_path, "attributes: [unclosed"))


@pytest.mark.parametrize(
    ("label", "normalized"),
    [("Main Bus:", "main bus"), ("  %Z  ", "%z"), ("O&M Manuals", "o m manuals")],
)
def test_normalize_label(label: str, normalized: str) -> None:
    assert normalize_label(label) == normalized
