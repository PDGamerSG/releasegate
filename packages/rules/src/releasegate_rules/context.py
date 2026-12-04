"""What a rule may look at: the package records, the project policy and specialist outputs.

Rules receive the policy through the context and never load it themselves, so one run
always decides under one policy, and a test can inject any policy it needs.

The outputs of tools 2 to 5 (controlling records, configuration match, authority checks
and review-note tracking) are optional typed slots. Each specialist defines its own
result model in a later backlog item; rules read it with :meth:`RuleContext.output`,
which checks the type, so no rule ever handles an untyped value.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.enums import ToolName
from releasegate_core.evidence import Evidence
from releasegate_core.policy import Policy
from releasegate_core.records import PackageRecords

SPECIALIST_INPUTS: frozenset[ToolName] = frozenset(
    {
        ToolName.RESOLVE_CONTROLLING_RECORDS,
        ToolName.MATCH_CONFIGURATION,
        ToolName.CHECK_AUTHORITY,
        ToolName.TRACK_REVIEW_NOTES,
    }
)
"""Tools 2 to 5, whose outputs feed the readiness rules (SPEC §5, tool 6)."""


class RuleContext(BaseModel):
    """Everything known about one package as of one moment, under one policy."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    records: PackageRecords
    policy: Policy
    outputs: dict[ToolName, BaseModel] = Field(default_factory=dict[ToolName, BaseModel])
    """Results of tools 2 to 5 for this package, when they have run."""

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.records.project_id != self.policy.project_id:
            raise ValueError(
                f"records of project {self.records.project_id} cannot be decided under "
                f"the policy of project {self.policy.project_id}"
            )
        unexpected = sorted(tool.value for tool in self.outputs if tool not in SPECIALIST_INPUTS)
        if unexpected:
            raise ValueError(f"rules only read the outputs of tools 2 to 5, not {unexpected}")
        return self

    @property
    def as_of(self) -> datetime:
        """The moment the records describe. Nothing later is known to the rules."""
        return self.records.as_of

    @property
    def as_of_date(self) -> date:
        """``as_of`` as a calendar date in the project's time zone."""
        return self.records.as_of.astimezone(self.policy.zone).date()

    def setting(self, path: str) -> tuple[object, Evidence]:
        """A dotted policy setting, such as ``commercial.require_deposit``, and its citation.

        Rules read their configuration through this method, so every decision that
        depends on a policy choice cites the line of the policy file that made it.
        An unknown path raises ``AttributeError``, which turns the rule ``unresolved``.
        """
        value: object = self.policy
        for part in path.split("."):
            value = getattr(value, part)
        return value, self.policy.cite(path, f"{path}: {_render(value)}")

    def output[T: BaseModel](self, tool: ToolName, kind: type[T]) -> T | None:
        """The output of ``tool`` as ``kind``, or ``None`` when that tool has not run.

        A value of another type raises ``TypeError``. Inside a rule that makes the rule
        ``unresolved``, never ``pass``.
        """
        value = self.outputs.get(tool)
        if value is None:
            return None
        if not isinstance(value, kind):
            raise TypeError(
                f"{tool.value} output is {type(value).__name__}, expected {kind.__name__}"
            )
        return value


def _render(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (set, frozenset, list, tuple)):
        items = sorted(str(getattr(item, "value", item)) for item in value)  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        return "[" + ", ".join(items) + "]"
    return str(getattr(value, "value", value))
