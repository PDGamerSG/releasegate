"""Drafts written by ``draft_actions`` (SPEC §5, tool 9).

A draft is text that a person reviews, edits and sends. ReleaseGate has no way to send
it, so ``status`` is always ``draft``.

Every numbered point of a draft names the findings or hand-offs it comes from. Its
evidence is listed once per draft in ``citations`` and referred to by number, the same
numbers the plain-text ``body`` shows in brackets. A reader can check each claim against
its source document.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from releasegate_core.enums import DraftKind, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence
from releasegate_core.ids import IdPrefix, parse_id

MAX_DRAFT_ENVELOPES = 20
"""Envelopes one ``draft_actions`` call accepts: one package's specialist outputs."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DraftSource(_Frozen):
    """The specialist output one point of a draft comes from."""

    run_id: str
    tool: ToolName
    rule: Annotated[str, Field(min_length=1)]
    """The finding's rule, or the hand-off's rule."""
    status: RuleStatus | None = None
    """The finding's status, or ``None`` when the point comes from a hand-off alone."""

    @field_validator("run_id")
    @classmethod
    def _run_id_is_prefixed_ulid(cls, value: str) -> str:
        parse_id(value, expected=IdPrefix.RUN)
        return value


class DraftPoint(_Frozen):
    """One numbered point of a draft, with what it rests on."""

    text: Annotated[str, Field(min_length=1)]
    sources: Annotated[list[DraftSource], Field(min_length=1)]
    cites: list[Annotated[int, Field(ge=1)]] = Field(default_factory=list[int])
    """1-based numbers into the draft's ``citations``. Empty only when the point reports
    evidence that is missing."""


class Draft(_Frozen):
    """One draft letter, request or RFI, for a person to review and send."""

    draft_id: str
    kind: DraftKind
    status: Literal["draft"] = "draft"
    """Always ``draft``. ReleaseGate never sends, so no other state exists."""
    project_id: str | None = None
    package_id: str | None = None
    to_role: Role
    from_role: Role
    """The role that reviews, approves and sends the draft."""
    subject: Annotated[str, Field(min_length=1)]
    points: Annotated[list[DraftPoint], Field(min_length=1)]
    citations: list[Evidence] = Field(default_factory=list[Evidence])
    body: Annotated[str, Field(min_length=1)]
    """Plain text with ``[n]`` markers and a numbered list of sources at the end."""
    synthetic_data: bool

    @field_validator("draft_id")
    @classmethod
    def _draft_id_is_prefixed_ulid(cls, value: str) -> str:
        parse_id(value, expected=IdPrefix.DRAFT)
        return value

    @model_validator(mode="after")
    def _citations_are_numbered_and_used(self) -> Self:
        used: set[int] = set()
        for point in self.points:
            for number in point.cites:
                if number > len(self.citations):
                    raise ValueError(
                        f"point cites [{number}], but only {len(self.citations)} citations exist"
                    )
                used.add(number)
        unused = set(range(1, len(self.citations) + 1)) - used
        if unused:
            raise ValueError(f"citations {sorted(unused)} are not cited by any point")
        return self


class DraftRequest(_Frozen):
    """Input of ``draft_actions``: specialist outputs for one package."""

    envelopes: Annotated[list[Envelope], Field(min_length=1, max_length=MAX_DRAFT_ENVELOPES)]
    """Envelopes from tools 2 to 8 for the same project and package, as returned."""


class DraftActionsResult(_Frozen):
    """The ``result`` of a ``draft_actions`` envelope."""

    drafts: list[Draft] = Field(default_factory=list[Draft])
    withheld: list[str] = Field(default_factory=list[str])
    """Drafts that were not written, and why. A release letter is withheld whenever any
    input reports a failing or unresolved check."""


__all__ = [
    "MAX_DRAFT_ENVELOPES",
    "Draft",
    "DraftActionsResult",
    "DraftPoint",
    "DraftRequest",
    "DraftSource",
]
