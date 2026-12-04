"""Generator labels: what each rendered file is and what a reader should find in it.

Labels are generator output. They record the document type, the package, which copy a
file is (native or degraded, with the expected readability), duplicates, and the facts
printed in the document. The evaluation harness uses them to score classification and
extraction. They are written to a folder apart from the documents, and product code never
reads them (``tests/test_product_boundaries.py``).

Labels are not answer keys. They never state a release decision: answer keys are written
separately, by someone who did not write the rules (AGENTS.md §3).
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from releasegate_core.enums import DocType

LABELS_SCHEMA = "releasegate-labels/1"

Reading = Literal["readable", "degraded", "needs_human"]


class _Label(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DocumentLabel(_Label):
    path: Annotated[str, Field(min_length=1)]
    """Path of the file relative to the documents root."""
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    doc_id: Annotated[str, Field(min_length=1)]
    """The scenario's id for the document; copies of one document share it."""
    doc_type: DocType
    package_tag: str | None
    copy_kind: str = "native"
    """``native``, or the degradation, for example ``flatbed-moderate``."""
    expected_reading: Reading = "readable"
    duplicate_of: str | None = None
    """For a re-upload under another name, the path of the original."""
    facts: dict[str, str] = Field(default_factory=dict[str, str])
    """Values printed in the document, keyed by field (``attribute.<key>`` for
    package attributes)."""
    generator: dict[str, float | int | str | None] = Field(
        default_factory=dict[str, float | int | str | None]
    )
    """Degradation parameters and seeds."""


class ScenarioLabels(_Label):
    synthetic: Literal[True] = True
    scenario_id: str
    package_tag: str
    description: str
    cases: list[int]
    documents: list[DocumentLabel]


class SetLabels(_Label):
    """Labels for one rendered project set."""

    schema_: Literal["releasegate-labels/1"] = Field(default=LABELS_SCHEMA, alias="schema")
    synthetic: Literal[True] = True
    project: str
    as_of: date
    project_documents: list[DocumentLabel]
    scenarios: list[ScenarioLabels]

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    def documents(self) -> list[DocumentLabel]:
        return [*self.project_documents, *(d for s in self.scenarios for d in s.documents)]
