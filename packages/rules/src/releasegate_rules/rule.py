"""The interface every release rule implements.

A rule reads a :class:`~releasegate_rules.context.RuleContext` and returns one or more
:class:`~releasegate_rules.result.RuleResult` values. It decides with deterministic code
only; a model never decides whether a package is ready (AGENTS.md, principle 1).

A rule should return ``unresolved`` itself when evidence is missing. If it raises
instead, the registry still records ``unresolved`` for it, never ``pass``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from typing import Final

from releasegate_core.enums import RuleId
from releasegate_core.evidence import Evidence
from releasegate_rules.context import RuleContext
from releasegate_rules.result import HandoffHint, NonEmptyEvidence, RuleResult

RULE_TITLES: Final[dict[RuleId, str]] = {
    RuleId.R1: "Controlling PO revision identified and executed",
    RuleId.R2: "Controlling submittal revision identified",
    RuleId.R3: "Disposition permits fabrication",
    RuleId.R4: "Approved-as-noted notes closed",
    RuleId.R5: "Configuration match",
    RuleId.R6: "Approver authority",
    RuleId.R7: "No later addenda or spec changes affecting the package",
    RuleId.R8: "Commercial prerequisites",
    RuleId.R9: "Early or partial release exception",
    RuleId.R10: "Evidence completeness",
}
"""Rule names as SPEC §6 gives them. The proof trace shows these."""


class Rule(ABC):
    """One release rule. Subclasses set ``id`` and implement :meth:`evaluate`."""

    id: RuleId

    @property
    def title(self) -> str:
        return RULE_TITLES[self.id]

    @abstractmethod
    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        """Check the rule for one package. Return at least one result."""

    def passed(
        self,
        *,
        code: str,
        detail: str,
        evidence: NonEmptyEvidence,
        subject: str | None = None,
        inputs: Mapping[str, str] | None = None,
    ) -> RuleResult:
        return RuleResult.passed(
            self.id, code=code, detail=detail, evidence=evidence, subject=subject, inputs=inputs
        )

    def failed(
        self,
        *,
        code: str,
        detail: str,
        evidence: NonEmptyEvidence,
        subject: str | None = None,
        inputs: Mapping[str, str] | None = None,
        handoff: HandoffHint | None = None,
    ) -> RuleResult:
        return RuleResult.failed(
            self.id,
            code=code,
            detail=detail,
            evidence=evidence,
            subject=subject,
            inputs=inputs,
            handoff=handoff,
        )

    def unresolved(
        self,
        *,
        code: str,
        detail: str,
        evidence: Iterable[Evidence] = (),
        subject: str | None = None,
        inputs: Mapping[str, str] | None = None,
        handoff: HandoffHint | None = None,
    ) -> RuleResult:
        return RuleResult.unresolved(
            self.id,
            code=code,
            detail=detail,
            evidence=evidence,
            subject=subject,
            inputs=inputs,
            handoff=handoff,
        )
