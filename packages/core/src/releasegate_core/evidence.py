"""Evidence, findings and hand-offs: the citation layer of every answer.

Every finding that passes or fails carries evidence. A document citation names the
document, its sha256, and a location (a page with a bounding box, a sheet row, or an
email part) together with a verbatim quote. Policy defaults are cited as assumptions
with their policy source, so they are never mistaken for document facts.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.enums import EvidenceKind, ExtractionMethod, Role, RuleStatus

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

BBox = tuple[float, float, float, float]
"""``(x0, y0, x1, y1)`` in PDF points, origin at the top-left of the page."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Evidence(_Frozen):
    """One citation.

    For ``document`` evidence, ``doc_id`` and ``sha256`` are required, plus at least one
    location: ``page`` (with an optional ``bbox``), ``row`` (spreadsheets), or
    ``locator`` (for example ``body`` of an email). ``assumption`` and ``policy``
    evidence must name their ``source``.
    """

    kind: EvidenceKind = EvidenceKind.DOCUMENT
    doc_id: str | None = None
    sha256: str | None = None
    page: Annotated[int, Field(ge=1)] | None = None
    bbox: BBox | None = None
    sheet: str | None = None
    row: Annotated[int, Field(ge=1)] | None = None
    column: str | None = None
    locator: str | None = None
    quote: Annotated[str, Field(min_length=1)]
    source: str | None = None
    method: ExtractionMethod | None = None

    @model_validator(mode="after")
    def _check_kind_requirements(self) -> Self:
        if self.kind is EvidenceKind.DOCUMENT:
            if not self.doc_id:
                raise ValueError("document evidence needs a doc_id")
            if self.sha256 is None or not _SHA256_RE.match(self.sha256):
                raise ValueError("document evidence needs a lowercase sha256 hex digest")
            if self.page is None and self.row is None and not self.locator:
                raise ValueError("document evidence needs a page, a row or a locator")
        elif self.kind in (EvidenceKind.ASSUMPTION, EvidenceKind.POLICY) and not self.source:
            raise ValueError(f"{self.kind.value} evidence must name its source")
        if self.bbox is not None:
            x0, y0, x1, y1 = self.bbox
            if x1 < x0 or y1 < y0:
                raise ValueError("bbox must be (x0, y0, x1, y1) with x1 >= x0 and y1 >= y0")
            if self.page is None:
                raise ValueError("a bbox needs the page it is on")
        return self


class Finding(_Frozen):
    """One rule or check outcome with its evidence.

    ``pass`` and ``fail`` must cite at least one piece of evidence. Only ``unresolved``
    may stand without it, because missing evidence is exactly what it reports.
    """

    rule: Annotated[str, Field(min_length=1)]
    status: RuleStatus
    detail: Annotated[str, Field(min_length=1)]
    code: str | None = None
    evidence: list[Evidence] = Field(default_factory=list[Evidence])

    @model_validator(mode="after")
    def _decisive_findings_need_evidence(self) -> Self:
        if self.status is not RuleStatus.UNRESOLVED and not self.evidence:
            raise ValueError(f"a {self.status.value} finding for {self.rule} needs evidence")
        return self


class Handoff(_Frozen):
    """Who must act, why, and exactly what evidence would settle the question."""

    role: Role
    reason: Annotated[str, Field(min_length=1)]
    evidence_needed: Annotated[str, Field(min_length=1)]
    question: str | None = None
    rule: str | None = None
    due_date: date | None = None
