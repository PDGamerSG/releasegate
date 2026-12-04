"""The proof trace: every rule, R1 to R10 in order, with its title and results.

The trace is what a person reads to see why a package is or is not ready, and what the
readiness envelope's findings are built from. It always covers all ten rules. A rule
that was not evaluated appears as ``unresolved`` with a code that says why, so a missing
rule can never be read as a passing one.
"""

from __future__ import annotations

from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from releasegate_core.enums import RuleId, RuleStatus
from releasegate_core.evidence import Finding
from releasegate_rules.result import RuleResult

_STATUS_ORDER: Final[dict[RuleStatus, int]] = {
    RuleStatus.FAIL: 0,
    RuleStatus.UNRESOLVED: 1,
    RuleStatus.PASS: 2,
}
"""Lower is worse. A rule with any failing result fails."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TraceEntry(_Frozen):
    """One rule in the proof trace."""

    rule: RuleId
    title: Annotated[str, Field(min_length=1)]
    results: Annotated[tuple[RuleResult, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _results_belong_to_the_rule(self) -> Self:
        foreign = sorted({r.rule.value for r in self.results if r.rule is not self.rule})
        if foreign:
            raise ValueError(f"the {self.rule.value} entry holds results of {foreign}")
        return self

    @computed_field
    @property
    def status(self) -> RuleStatus:
        """``fail`` if any result fails, else ``unresolved`` if any is, else ``pass``."""
        return min((r.status for r in self.results), key=_STATUS_ORDER.__getitem__)


class ProofTrace(_Frozen):
    """The rule-by-rule outcome for one package, in R1 to R10 order."""

    entries: tuple[TraceEntry, ...]

    @model_validator(mode="after")
    def _covers_every_rule_in_order(self) -> Self:
        rules = [entry.rule for entry in self.entries]
        if rules != list(RuleId):
            shown = ", ".join(rule.value for rule in rules)
            raise ValueError(f"a proof trace lists R1 to R10 once each, in order; got [{shown}]")
        return self

    def entry(self, rule: RuleId) -> TraceEntry:
        return self.entries[list(RuleId).index(rule)]

    def status_of(self, rule: RuleId) -> RuleStatus:
        return self.entry(rule).status

    def rules_with(self, status: RuleStatus) -> list[RuleId]:
        """Rules whose overall status is ``status``, in R1 to R10 order."""
        return [entry.rule for entry in self.entries if entry.status is status]

    @property
    def results(self) -> tuple[RuleResult, ...]:
        """Every result, rule by rule, in the order each rule reported them."""
        return tuple(result for entry in self.entries for result in entry.results)

    def findings(self) -> list[Finding]:
        """The envelope findings, in proof-trace order."""
        return [result.to_finding() for result in self.results]
