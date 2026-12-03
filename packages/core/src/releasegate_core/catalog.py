"""Release-critical attribute catalogs, one per package type.

A catalog lists the configuration attributes the release decision compares between the
controlling PO and the approved submittal. Each attribute declares:

* ``kind``: how its value is read and normalized (a current, a voltage system, a set of
  UL standards, free text and so on);
* ``mode``: how the PO requirement and the submittal offer are compared;
* ``release_critical``: whether a difference blocks release (SPEC §6, R5);
* ``synonyms``: the labels under which the attribute appears in documents.

Catalogs are YAML files shipped in ``releasegate_core/catalogs/``. The loader rejects
unknown modes or kinds, and combinations that cannot be compared.
"""

from __future__ import annotations

import re
from decimal import Decimal
from enum import StrEnum
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from releasegate_core.enums import PackageType
from releasegate_core.yaml_loader import YamlLoadError, load_yaml_model


class ComparisonMode(StrEnum):
    """How a submittal value is checked against the PO requirement."""

    EXACT = "exact"
    """Equal after normalization."""
    AT_LEAST = "at_least"
    """Submittal value is greater than or equal to the PO value (ratings)."""
    AT_MOST = "at_most"
    """Submittal value is less than or equal to the PO value."""
    SET_EQUAL = "set_equal"
    """Same set of items, in any order (listing standards)."""
    TOLERANCE = "tolerance"
    """Within a stated absolute or relative tolerance (impedance)."""


class ValueKind(StrEnum):
    """How an attribute's raw text is read and normalized."""

    CURRENT = "current"
    VOLTAGE = "voltage"
    VOLTAGE_SYSTEM = "voltage_system"
    APPARENT_POWER = "apparent_power"
    REAL_POWER = "real_power"
    PERCENT = "percent"
    FREQUENCY = "frequency"
    BREAKER_FRAME = "breaker_frame"
    BREAKER_TRIP = "breaker_trip"
    INTERRUPTING = "interrupting"
    SCCR = "sccr"
    WITHSTAND = "withstand"
    PHASE_WIRE = "phase_wire"
    NEMA = "nema"
    STANDARDS = "standards"
    MATERIAL = "material"
    WINDING = "winding"
    INTEGER = "integer"
    ENUM = "enum"
    TEXT = "text"


ORDERED_KINDS = frozenset(
    {
        ValueKind.CURRENT,
        ValueKind.VOLTAGE,
        ValueKind.APPARENT_POWER,
        ValueKind.REAL_POWER,
        ValueKind.PERCENT,
        ValueKind.FREQUENCY,
        ValueKind.BREAKER_FRAME,
        ValueKind.BREAKER_TRIP,
        ValueKind.INTERRUPTING,
        ValueKind.SCCR,
        ValueKind.WITHSTAND,
        ValueKind.INTEGER,
    }
)
"""Kinds whose values are ordered numbers, so at_least, at_most and tolerance apply."""

SET_KINDS = frozenset({ValueKind.STANDARDS})


def normalize_label(text: str) -> str:
    """Lowercase, drop punctuation and collapse spaces: ``"Main Bus:"`` -> ``"main bus"``."""
    return " ".join(re.findall(r"[a-z0-9%]+", text.lower()))


class Tolerance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    relative_percent: Annotated[Decimal, Field(gt=0)] | None = None
    absolute: Annotated[Decimal, Field(gt=0)] | None = None
    """In the attribute's base unit."""

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.relative_percent is None) == (self.absolute is None):
            raise ValueError("tolerance needs exactly one of relative_percent or absolute")
        return self


class AttributeSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    label: Annotated[str, Field(min_length=1)]
    kind: ValueKind
    mode: ComparisonMode = ComparisonMode.EXACT
    release_critical: bool
    synonyms: Annotated[list[str], Field(min_length=1)]
    enum_values: dict[str, list[str]] | None = None
    """Canonical value to the wordings that mean it. Required for ``enum`` kinds."""
    tolerance: Tolerance | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        ordered_modes = {ComparisonMode.AT_LEAST, ComparisonMode.AT_MOST, ComparisonMode.TOLERANCE}
        if self.mode in ordered_modes and self.kind not in ORDERED_KINDS:
            raise ValueError(f"{self.key}: mode {self.mode.value} needs a numeric kind")
        if self.mode is ComparisonMode.SET_EQUAL and self.kind not in SET_KINDS:
            raise ValueError(f"{self.key}: set_equal needs a set kind")
        if (self.mode is ComparisonMode.TOLERANCE) != (self.tolerance is not None):
            raise ValueError(f"{self.key}: tolerance is required exactly when mode is tolerance")
        if (self.kind is ValueKind.ENUM) != (self.enum_values is not None):
            raise ValueError(f"{self.key}: enum_values are required exactly for enum kinds")
        return self

    @property
    def normalized_synonyms(self) -> frozenset[str]:
        return frozenset(normalize_label(s) for s in [self.label, *self.synonyms])

    def canonical_enum(self, text: str) -> str | None:
        """Map a wording to its canonical enum value, or ``None`` if unknown."""
        if self.enum_values is None:
            return None
        wanted = normalize_label(text)
        for canonical, wordings in self.enum_values.items():
            if wanted in {normalize_label(w) for w in [canonical, *wordings]}:
                return canonical
        return None


class AttributeCatalog(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    package_type: PackageType
    version: Annotated[int, Field(ge=1)]
    description: str
    attributes: Annotated[list[AttributeSpec], Field(min_length=1)]

    @model_validator(mode="after")
    def _unique_keys_and_labels(self) -> Self:
        keys = [a.key for a in self.attributes]
        duplicates = sorted({k for k in keys if keys.count(k) > 1})
        if duplicates:
            raise ValueError(f"duplicate attribute keys: {', '.join(duplicates)}")
        owners: dict[str, list[AttributeSpec]] = {}
        for attribute in self.attributes:
            for synonym in attribute.normalized_synonyms:
                owners.setdefault(synonym, []).append(attribute)
        for synonym, sharing in owners.items():
            kinds = [a.kind for a in sharing]
            if len(set(kinds)) != len(kinds):
                names = ", ".join(a.key for a in sharing)
                raise ValueError(f"label {synonym!r} is ambiguous between {names}")
        return self

    def get(self, key: str) -> AttributeSpec:
        for attribute in self.attributes:
            if attribute.key == key:
                return attribute
        raise KeyError(f"{self.package_type.value} catalog has no attribute {key!r}")

    def keys(self) -> list[str]:
        return [a.key for a in self.attributes]

    def critical(self) -> list[AttributeSpec]:
        return [a for a in self.attributes if a.release_critical]

    def match_label(self, label: str) -> list[AttributeSpec]:
        """Attributes a document label may refer to. Several only when kinds differ,
        for example "main breaker" carries both frame and trip."""
        wanted = normalize_label(label)
        return [a for a in self.attributes if wanted in a.normalized_synonyms]


class CatalogError(ValueError):
    """Raised when a catalog file cannot be loaded."""


CATALOG_PACKAGE = "releasegate_core.catalogs"


def load_catalog_file(path: Path) -> AttributeCatalog:
    try:
        return load_yaml_model(path, AttributeCatalog)
    except (YamlLoadError, ValidationError) as exc:
        raise CatalogError(str(exc)) from exc


@cache
def load_catalog(package_type: PackageType) -> AttributeCatalog:
    """Load the bundled catalog for a package type. ``other`` has no catalog."""
    resource = resources.files(CATALOG_PACKAGE) / f"{package_type.value}.yaml"
    if not resource.is_file():
        raise CatalogError(f"no attribute catalog for package type {package_type.value!r}")
    with resources.as_file(resource) as path:
        catalog = load_catalog_file(path)
    if catalog.package_type is not package_type:
        raise CatalogError(f"{path.name} declares package_type {catalog.package_type.value}")
    return catalog


def available_catalogs() -> list[PackageType]:
    return [
        t for t in PackageType if (resources.files(CATALOG_PACKAGE) / f"{t.value}.yaml").is_file()
    ]
