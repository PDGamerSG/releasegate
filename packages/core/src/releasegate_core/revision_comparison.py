"""Read-only comparison of two controlling-record envelopes."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

from releasegate_core.enums import EnvelopeStatus
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Finding, Handoff
from releasegate_core.records import Grounded


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RevisionComparisonRequest(_Frozen):
    snapshots: tuple[Envelope, Envelope]
    """Two resolve_controlling_records outputs for the same package, in either order."""


class RevisionRun(_Frozen):
    run_id: str
    as_of: AwareDatetime
    status: EnvelopeStatus
    findings: list[Finding]
    handoffs: list[Handoff]


class RevisionChange(_Frozen):
    field: str
    status: Literal["changed", "unknown"]
    before: Grounded[str] | None
    after: Grounded[str] | None


class RevisionComparison(_Frozen):
    project_id: str
    package_id: str
    synthetic_data: bool
    before: RevisionRun
    after: RevisionRun
    changes: list[RevisionChange]
