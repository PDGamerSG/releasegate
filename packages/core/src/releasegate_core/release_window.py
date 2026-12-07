"""The result of ``compute_release_window`` (SPEC §5 tool 7, §7.1) and its request.

The window is computed in ``releasegate_schedule.window`` and returned inside a
``releasegate/1.0`` envelope as ``result``. This module only fixes the shape, so the web
app, the calendar, the executive brief and ``rank_release_priority`` can read it.

Every date is a plain ``YYYY-MM-DD`` date in the project's time zone. ``latest_release``
and ``optimistic_release`` are the binding dates: the latest day the gating event
(``binding_event``) may happen for the package to reach site by its required-on-site
date with the longest (conservative) or shortest (optimistic) quoted lead time. They
are ``None`` when the window cannot be computed, and when the lead-time clock is
already running (an ARO quote with an order on file, or an approval-based quote whose
drawings are approved); then the slack compares the expected ship date with the latest
ship date instead.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from releasegate_core.enums import ClockBasis, WeekType
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence
from releasegate_core.records import PackageRecords


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class InputSource(StrEnum):
    """Where one input of the window came from."""

    QUOTE = "quote"
    SCHEDULE = "schedule"
    PURCHASE_ORDER = "purchase_order"
    STAMP = "stamp"
    READINESS = "readiness"
    """The readiness verdict passed in with the request."""
    POLICY = "policy"
    """A project policy setting, such as the site buffer."""
    ASSUMPTION = "assumption"
    """A policy default used because the documents are silent. Always labeled."""
    MISSING = "missing"
    """Nobody has stated it. The window needs a person."""


class BindingEvent(StrEnum):
    """The event whose deadline ``latest_release`` and ``optimistic_release`` give."""

    RELEASE_TO_MANUFACTURE = "release_to_manufacture"
    """``from_release`` quotes: the release itself starts the clock."""
    DRAWING_APPROVAL = "drawing_approval"
    """``from_drawing_approval`` quotes with approval still pending."""
    RESUBMITTAL = "resubmittal"
    """``from_drawing_approval`` quotes that still need a resubmittal: the approval
    deadline less one review cycle."""
    PURCHASE_ORDER = "purchase_order"
    """``aro`` quotes with no executed order on file: the order itself starts the clock."""
    CLOCK_RUNNING = "clock_running"
    """The clock has already started (order placed, or drawings approved). No deadline
    remains for the event that starts it; the slack is the margin on the ship date."""


class TransitSource(StrEnum):
    QUOTE = "quote"
    POLICY_DEFAULT = "policy_default"
    UNKNOWN = "unknown"


class ApprovalStatus(StrEnum):
    """Drawing approval state, read from a supplied readiness verdict."""

    APPROVED = "approved"
    PENDING = "pending"
    RESUBMITTAL_REQUIRED = "resubmittal_required"
    UNKNOWN = "unknown"
    """No readiness verdict was supplied."""


class WindowInput(_Frozen):
    """One input of the calculation, with its value as text and its source."""

    name: Annotated[str, Field(min_length=1)]
    value: str | None
    """``None`` when the input is missing."""
    source: InputSource
    evidence: list[Evidence] = Field(default_factory=list[Evidence])


class ScheduleLink(_Frozen):
    """The schedule activity of the package with the least total float."""

    activity_code: Annotated[str, Field(min_length=1)]
    total_float_days: int | None
    """Printed float when the schedule gives one, otherwise the critical path result."""
    float_source: str | None
    """``printed``, ``computed`` or ``None`` when neither is available."""
    critical: bool | None
    evidence: list[Evidence] = Field(default_factory=list[Evidence])


class ReleaseWindowResult(_Frozen):
    """``result`` of a ``compute_release_window`` envelope."""

    clock_basis: ClockBasis
    week_type: WeekType
    lead_time_weeks: list[int | float] | None
    """``[min, max]`` as quoted. ``None`` when the quote gives no maximum."""
    ros_date: dt.date | None
    transit_days: int | None
    transit_source: TransitSource
    site_buffer_days: int
    review_cycle_days: int | None = None
    """Set when a review cycle was subtracted or would be if a resubmittal is needed."""
    approval_status: ApprovalStatus | None = None
    """Only for ``from_drawing_approval`` quotes."""
    binding_event: BindingEvent | None = None
    clock_start: dt.date | None = None
    """The order date or approval date when the clock is already running."""
    latest_arrival: dt.date | None = None
    """Latest delivery to site: ROS less the site buffer, on a site workday."""
    latest_ship: dt.date | None = None
    """Latest ex-works date: the latest arrival less transit, on a factory workday."""
    latest_approval: dt.date | None = None
    latest_resubmittal: dt.date | None = None
    latest_release: dt.date | None = None
    optimistic_release: dt.date | None = None
    expected_ship: dt.date | None = None
    """Ship date at the longest lead time, when the clock is running."""
    optimistic_ship: dt.date | None = None
    slack_days: int | None = None
    optimistic_slack_days: int | None = None
    window_closed: bool | None = None
    days_closed: int | None = None
    """How many days ago the conservative window closed (or how late the conservative
    ship date is), when it has closed."""
    gated_by_drawings: bool | None = None
    """``aro`` quotes: whether release is still waiting on drawings."""
    action_due_date: dt.date | None = None
    """The date the gating action is due: ``action_lead_days`` site workdays before the
    binding date, never before ``as_of``."""
    schedule_activity: ScheduleLink | None = None
    cost_of_delay_per_day_usd: Decimal | None = None
    as_of_date: dt.date
    factory_calendar: str
    site_calendar: str
    inputs: list[WindowInput] = Field(default_factory=list[WindowInput])


class ReleaseWindowRequest(_Frozen):
    """Input of ``POST /v1/release-window``: one package snapshot and, optionally, its
    readiness verdict, which tells the window whether a resubmittal is still needed."""

    records: PackageRecords
    readiness: Envelope | None = None


def same_assessment_inputs(
    readiness: Envelope, window: Envelope, result: ReleaseWindowResult
) -> bool:
    """Check that the results refer to the same records, policy and assessment date."""
    input_hash = readiness.result.get("input_hash")
    return (
        isinstance(input_hash, str)
        and bool(input_hash)
        and readiness.project_id == window.project_id
        and readiness.package_id == window.package_id
        and readiness.as_of == window.as_of
        and any(i.name == "assessment_input_hash" and i.value == input_hash for i in result.inputs)
    )


__all__ = [
    "ApprovalStatus",
    "BindingEvent",
    "InputSource",
    "ReleaseWindowRequest",
    "ReleaseWindowResult",
    "ScheduleLink",
    "TransitSource",
    "WindowInput",
    "same_assessment_inputs",
]
