"""Weekly summary of existing readiness and release-window results."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_core.enums import DecisionStatus
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff

MAX_BRIEF_ENVELOPES = 200


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ExecutiveBriefRequest(_Frozen):
    envelopes: Annotated[list[Envelope], Field(min_length=1, max_length=MAX_BRIEF_ENVELOPES)]


class BriefWindow(_Frozen):
    run_id: str
    as_of: AwareDatetime
    latest_release: date
    days_left: int
    due_this_week: bool
    citations: Annotated[list[Evidence], Field(min_length=1)]


class BriefPackage(_Frozen):
    project_id: str
    package_id: str
    run_id: str
    as_of: AwareDatetime
    status: DecisionStatus
    synthetic_data: bool
    summary: str
    findings: list[Finding]
    handoffs: list[Handoff]
    window: BriefWindow | None


class ExecutiveBrief(_Frozen):
    week_starts: date
    week_ends: date
    synthetic_data: bool
    packages: list[BriefPackage]
