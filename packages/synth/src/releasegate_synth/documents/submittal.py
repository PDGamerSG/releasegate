"""Synthetic submittals: shop drawing and product data packages from the manufacturer.

A :class:`Submittal` is one revision of one submittal. It is made of sheets, and each sheet
may carry release-critical attributes as printed. Revisions are named the way the vendor
names them: letters (A, B, C) or numbers (0, 1, 2).
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import PackageType
from releasegate_synth.documents.po import AttributeValue
from releasegate_synth.registry import SyntheticOrganization, SyntheticPerson

RevisionName = Annotated[str, Field(pattern=r"^[A-Z0-9]{1,3}$")]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Sheet(_Model):
    number: Annotated[str, Field(pattern=r"^[A-Z]{1,3}-?[0-9]{1,4}[A-Z]?$")]
    title: Annotated[str, Field(min_length=1)]
    attributes: list[AttributeValue] = Field(default_factory=list[AttributeValue])
    notes: tuple[str, ...] = ()
    """General notes printed on the sheet."""


class SubmittalRevisionEntry(_Model):
    revision: RevisionName
    issued: date
    description: Annotated[str, Field(min_length=1)]


class SubmittalLayout(StrEnum):
    A = "a"
    """Shop drawing set: landscape sheets, border, title block, revision letters."""
    B = "b"
    """Product data package: portrait data sheets under a vendor header band."""


class Submittal(_Model):
    """One revision of one submittal."""

    synthetic: Literal[True] = True
    number: Annotated[str, Field(pattern=r"^[0-9A-Z][0-9A-Z .-]*$")]
    """Often the spec section plus a sequence, such as ``26 23 00-003``."""
    revision: RevisionName
    issued: date
    project_code: str
    project_name: str
    site: str
    contractor: SyntheticOrganization
    vendor: SyntheticOrganization
    vendor_contact: SyntheticPerson
    package_tag: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$")]
    package_type: PackageType
    package_title: str
    po_number: str | None = None
    spec_section: str | None = None
    sheets: Annotated[list[Sheet], Field(min_length=1)]
    deviations: tuple[str, ...] = ()
    """Deviations from the contract documents, disclosed in writing."""
    history: Annotated[list[SubmittalRevisionEntry], Field(min_length=1)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.history[-1].revision != self.revision or self.history[-1].issued != self.issued:
            raise ValueError("the last history entry must describe this revision")
        names = [entry.revision for entry in self.history]
        if len(set(names)) != len(names):
            raise ValueError("a revision appears twice in the history")
        numbers = [sheet.number for sheet in self.sheets]
        if len(set(numbers)) != len(numbers):
            raise ValueError("duplicate sheet numbers")
        seen: dict[str, str] = {}
        for sheet in self.sheets:
            for attribute in sheet.attributes:
                if seen.setdefault(attribute.key, attribute.value) != attribute.value:
                    raise ValueError(f"{attribute.key} has different values on different sheets")
        if self.package_type is not PackageType.OTHER:
            unknown = sorted(set(seen) - set(load_catalog(self.package_type).keys()))
            if unknown:
                raise ValueError(f"not in the {self.package_type.value} catalog: {unknown}")
        return self

    @property
    def attributes(self) -> list[AttributeValue]:
        """Every attribute offered, once, in sheet order."""
        out: dict[str, AttributeValue] = {}
        for sheet in self.sheets:
            for attribute in sheet.attributes:
                out.setdefault(attribute.key, attribute)
        return list(out.values())

    def label_for(self, attribute: AttributeValue) -> str:
        if attribute.label is not None:
            return attribute.label
        if self.package_type is PackageType.OTHER:
            return attribute.key.replace("_", " ").capitalize()
        return load_catalog(self.package_type).get(attribute.key).label
