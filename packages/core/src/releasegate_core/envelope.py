"""The ``releasegate/1.0`` envelope returned by every specialist (SPEC §8).

The envelope is a contract. Changing its shape needs a new schema version, updated JSON
Schemas under ``packages/core/schemas/`` and updated tests.

Validation enforces the safety rules that can be checked from the envelope alone:

* ``blocked`` and ``needs_human`` always carry a hand-off.
* A readiness verdict of ``ready`` or ``ready_partial`` must show every rule R1 to R10
  passing with evidence. No other shape can claim readiness.
* A ``blocked`` verdict lists at least one failing rule, and ``needs_human`` at least one
  unresolved rule.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Final, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from releasegate_core.enums import EnvelopeStatus, RuleId, RuleStatus, ToolName
from releasegate_core.evidence import Finding, Handoff
from releasegate_core.ids import IdPrefix, parse_id

SCHEMA_VERSION: Final = "releasegate/1.0"


class ModelUsage(BaseModel):
    """One language-model call, metered (SPEC §19 rule 8)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model: Annotated[str, Field(min_length=1)]
    purpose: str | None = None
    input_tokens: Annotated[int, Field(ge=0)] = 0
    output_tokens: Annotated[int, Field(ge=0)] = 0
    cost_usd: Annotated[float, Field(ge=0)] = 0.0
    latency_ms: Annotated[int, Field(ge=0)] = 0
    cached: bool = False
    """True when the response was served from the extraction cache or a cassette."""
    prompt_id: str | None = None
    prompt_version: str | None = None
    prompt_hash: str | None = None


_READINESS_PASS_STATES: Final = frozenset({EnvelopeStatus.READY, EnvelopeStatus.READY_PARTIAL})
_HANDOFF_STATES: Final = frozenset({EnvelopeStatus.BLOCKED, EnvelopeStatus.NEEDS_HUMAN})


class Envelope(BaseModel):
    """Structured, cited answer from one specialist."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        populate_by_name=True,
        serialize_by_alias=True,
    )

    schema_version: Literal["releasegate/1.0"] = Field(default=SCHEMA_VERSION, alias="schema")
    tool: ToolName
    run_id: str
    as_of: AwareDatetime
    project_id: str | None = None
    package_id: str | None = None
    synthetic_data: bool
    status: EnvelopeStatus
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]
    confidence_basis: list[str] = Field(default_factory=list[str])
    summary: Annotated[str, Field(min_length=1)]
    findings: list[Finding] = Field(default_factory=list[Finding])
    handoff: Handoff | None = None
    """The primary hand-off: the first action that unblocks the package."""
    handoffs: list[Handoff] = Field(default_factory=list[Handoff])
    """Every hand-off, one per failing or unresolved concern, primary first."""
    result: dict[str, Any] = Field(default_factory=dict[str, Any])
    model_usage: list[ModelUsage] = Field(default_factory=list[ModelUsage])
    timing_ms: Annotated[int, Field(ge=0)] = 0
    warnings: list[str] = Field(default_factory=list[str])

    @field_validator("run_id")
    @classmethod
    def _run_id_is_prefixed_ulid(cls, value: str) -> str:
        parse_id(value, expected=IdPrefix.RUN)
        return value

    @model_validator(mode="after")
    def _check_safety_rules(self) -> Self:
        if self.status in _HANDOFF_STATES and self.handoff is None:
            raise ValueError(f"a {self.status.value} envelope must name a hand-off")
        if self.handoff is not None and self.handoffs and self.handoffs[0] != self.handoff:
            raise ValueError("handoffs must start with the primary handoff")
        if self.tool is ToolName.CHECK_RELEASE_READINESS:
            self._check_readiness_shape()
        return self

    def _check_readiness_shape(self) -> None:
        by_rule: dict[str, list[Finding]] = {}
        for finding in self.findings:
            by_rule.setdefault(finding.rule, []).append(finding)
        if self.status in _READINESS_PASS_STATES:
            for rule in RuleId:
                rule_findings = by_rule.get(rule.value, [])
                if not rule_findings:
                    raise ValueError(f"{self.status.value} requires a finding for {rule.value}")
                if any(f.status is not RuleStatus.PASS for f in rule_findings):
                    raise ValueError(f"{self.status.value} requires {rule.value} to pass")
        elif self.status is EnvelopeStatus.BLOCKED:
            if not any(f.status is RuleStatus.FAIL for f in self.findings):
                raise ValueError("blocked requires at least one failing rule")
        elif self.status is EnvelopeStatus.NEEDS_HUMAN and not any(
            f.status is RuleStatus.UNRESOLVED for f in self.findings
        ):
            raise ValueError("needs_human requires at least one unresolved rule")

    @property
    def total_cost_usd(self) -> float:
        return sum(usage.cost_usd for usage in self.model_usage)

    def to_json(self) -> str:
        return self.model_dump_json(by_alias=True)


def utc_now() -> datetime:
    """Timezone-aware current time, for ``as_of`` defaults at the edges of the system."""
    return datetime.now(UTC)
