"""The result of ``rank_release_priority`` (SPEC §5 tool 8, §7.2) and its request.

The ranking reads envelopes the specialists already returned: each package's
``check_release_readiness`` verdict and its ``compute_release_window``. The window
carries the slack, the linked schedule activity's float and the policy's cost of delay,
so the ranking needs nothing else. Rows are returned in rank order inside the
``releasegate/1.0`` envelope's ``result``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from releasegate_core.enums import Role, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence
from releasegate_core.ids import IdPrefix, parse_id

MAX_PRIORITY_ENVELOPES = 400
"""Envelopes one ranking accepts: a readiness verdict and a window for 200 packages."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PrioritySource(_Frozen):
    run_id: str
    tool: ToolName

    @field_validator("run_id")
    @classmethod
    def _run_id_is_prefixed_ulid(cls, value: str) -> str:
        parse_id(value, expected=IdPrefix.RUN)
        return value


class PriorityRow(_Frozen):
    """One package in the ranking, with what to do next, who does it and by when."""

    rank: Annotated[int, Field(ge=1)]
    project_id: str
    package_id: str
    status: str
    """The readiness decision, or ``unknown`` when no verdict was supplied."""
    severity: Annotated[int, Field(ge=0, le=4)]
    """Sort key 1: 0 blocked with the window closed, 1 blocked, 2 needs a person (or no
    verdict), 3 ready for a partial release, 4 ready."""
    slack_days: int | None
    optimistic_slack_days: int | None = None
    window_closed: bool | None = None
    latest_release: dt.date | None = None
    total_float_days: int | None = None
    critical: bool | None = None
    cost_of_delay_per_day_usd: Decimal | None = None
    next_action: Annotated[str, Field(min_length=1)]
    owner_role: Role
    due_date: dt.date | None
    """When the action must be done to keep the window: the earlier of the hand-off's
    due date and the window's action due date, never before ``as_of``."""
    overdue_days: int | None = None
    """Days the due date had already passed on ``as_of``, when it had."""
    reason: Annotated[str, Field(min_length=1)]
    """The sort keys in words."""
    evidence: list[Evidence] = Field(default_factory=list[Evidence])
    sources: Annotated[list[PrioritySource], Field(min_length=1)]


class PriorityResult(_Frozen):
    """``result`` of a ``rank_release_priority`` envelope."""

    as_of_date: dt.date
    projects: list[str]
    sort_keys: list[str]
    rows: list[PriorityRow]


class PriorityRequest(_Frozen):
    """Input of ``POST /v1/priority`` and the MCP tool: readiness and window envelopes
    from any packages of any projects, exactly as they were returned."""

    envelopes: Annotated[list[Envelope], Field(min_length=1, max_length=MAX_PRIORITY_ENVELOPES)]


__all__ = [
    "MAX_PRIORITY_ENVELOPES",
    "PriorityRequest",
    "PriorityResult",
    "PriorityRow",
    "PrioritySource",
]
