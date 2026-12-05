"""Release calendar events built from specialist outputs (RG-203, ADR 0009).

A calendar event is a date a person should see in their own calendar: a hand-off that
is due, or the latest and optimistic release dates of a package's window. Every event
names the runs it comes from and cites the evidence behind its date, so a reader can
check it against the source documents.

The calendar is not a ``releasegate/1.0`` envelope. It is a read-only view over
envelopes the specialists already returned, and ``ToolName`` stays closed.
"""

from __future__ import annotations

import datetime as dt
import re
from enum import StrEnum
from typing import Annotated, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from releasegate_core.enums import Role, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence
from releasegate_core.ids import IdPrefix, parse_id

MAX_CALENDAR_ENVELOPES = 200
"""Envelopes one calendar request accepts: the outputs for every package of a project."""

_UID_RE = re.compile(r"^[0-9a-f]{32}@releasegate$")


class CalendarEventKind(StrEnum):
    """What the date of a calendar event means."""

    HANDOFF_DUE = "handoff_due"
    """A hand-off's due date: the named role must act by then."""
    LATEST_RELEASE = "latest_release"
    """The latest safe release date of a package's window."""
    OPTIMISTIC_RELEASE = "optimistic_release"
    """The release date that still works if the shortest quoted lead time holds."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CalendarSource(_Frozen):
    """The specialist output a calendar event comes from."""

    run_id: str
    tool: ToolName
    rule: str | None = None
    """The hand-off's rule, when the event comes from a hand-off that names one."""

    @field_validator("run_id")
    @classmethod
    def _run_id_is_prefixed_ulid(cls, value: str) -> str:
        parse_id(value, expected=IdPrefix.RUN)
        return value


class CalendarEvent(_Frozen):
    """One all-day date in the release calendar, with what it rests on."""

    uid: str
    """Stable across re-runs: it hashes what the event is about, never its date, so a
    moved date updates the same calendar entry."""
    kind: CalendarEventKind
    date: dt.date
    project_id: str | None = None
    package_id: str | None = None
    title: Annotated[str, Field(min_length=1)]
    description: Annotated[str, Field(min_length=1)]
    """Plain text: the reason, the sources, and each citation with its quote."""
    role: Role | None = None
    """The role that must act. Always set for a hand-off."""
    sources: Annotated[list[CalendarSource], Field(min_length=1)]
    citations: list[Evidence] = Field(default_factory=list[Evidence])
    synthetic_data: bool

    @field_validator("uid")
    @classmethod
    def _uid_is_a_hash(cls, value: str) -> str:
        if not _UID_RE.match(value):
            raise ValueError("uid must be 32 lowercase hex characters followed by @releasegate")
        return value

    @model_validator(mode="after")
    def _handoffs_name_a_role(self) -> Self:
        if self.kind is CalendarEventKind.HANDOFF_DUE and self.role is None:
            raise ValueError("a hand-off event must name the role that acts")
        return self


class CalendarRequest(_Frozen):
    """Input of the calendar: specialist outputs from any packages of a project."""

    envelopes: Annotated[list[Envelope], Field(min_length=1, max_length=MAX_CALENDAR_ENVELOPES)]


class CalendarResult(_Frozen):
    """The release calendar: events in date order, and the dates that could not be set."""

    name: Annotated[str, Field(min_length=1)]
    as_of: AwareDatetime
    """The latest ``as_of`` of the input envelopes. Slack is counted from its date."""
    events: list[CalendarEvent] = Field(default_factory=list[CalendarEvent])
    skipped: list[str] = Field(default_factory=list[str])
    """Release windows that gave no date, and why. They are never guessed."""
    synthetic_data: bool

    @model_validator(mode="after")
    def _uids_are_unique(self) -> Self:
        uids = [event.uid for event in self.events]
        if len(uids) != len(set(uids)):
            raise ValueError("calendar event uids must be unique")
        return self


__all__ = [
    "MAX_CALENDAR_ENVELOPES",
    "CalendarEvent",
    "CalendarEventKind",
    "CalendarRequest",
    "CalendarResult",
    "CalendarSource",
]
