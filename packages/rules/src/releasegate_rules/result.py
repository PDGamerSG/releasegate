"""The outcome of one rule check: status, stable code, evidence and hand-off hint.

A ``pass`` or a ``fail`` is a claim about the documents, so it must cite them. This is
enforced twice:

* **By type.** :meth:`RuleResult.passed` and :meth:`RuleResult.failed` take
  :data:`NonEmptyEvidence`, a tuple with at least one element, so pyright rejects a call
  that could pass no evidence. :func:`collect_evidence` turns any iterable into that type
  or into ``None``, which forces the caller to handle the uncited case explicitly.
* **At runtime.** The model validator rejects a ``pass`` or ``fail`` without evidence
  however it was built: direct construction, ``model_validate`` or JSON.

Only ``unresolved`` may stand without evidence, because missing evidence is exactly what
it reports (AGENTS.md, principles 2 and 3).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.enums import Role, RuleId, RuleStatus
from releasegate_core.evidence import Evidence, Finding, Handoff

type NonEmptyEvidence = tuple[Evidence, *tuple[Evidence, ...]]
"""At least one citation. The only evidence type a ``pass`` or ``fail`` accepts."""

_CODE_RE = re.compile(r"^(R(?:10|[1-9]))\.[a-z][a-z0-9_]*$")


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def collect_evidence(*groups: Iterable[Evidence]) -> NonEmptyEvidence | None:
    """Join citations in order, dropping exact repeats.

    Returns ``None`` when there is nothing to cite, so a rule cannot reach
    :meth:`RuleResult.passed` or :meth:`RuleResult.failed` without deciding what an
    uncited outcome means (usually ``unresolved``).
    """
    unique = list(dict.fromkeys(item for group in groups for item in group))
    if not unique:
        return None
    first, *rest = unique
    return (first, *rest)


def rule_code(rule: RuleId, name: str) -> str:
    """The stable machine code for an outcome, such as ``R5.attribute_mismatch``."""
    return f"{rule.value}.{name}"


class HandoffHint(_Frozen):
    """Who should act on a failing or unresolved result, and what would settle it.

    The hand-off builder (RG-054) turns hints into envelope hand-offs and adds the due
    date from the release window.
    """

    role: Role
    reason: Annotated[str, Field(min_length=1)]
    evidence_needed: Annotated[str, Field(min_length=1)]
    question: str | None = None

    def to_handoff(self, rule: RuleId, due_date: date | None = None) -> Handoff:
        return Handoff(
            role=self.role,
            reason=self.reason,
            evidence_needed=self.evidence_needed,
            question=self.question,
            rule=rule.value,
            due_date=due_date,
        )


class RuleResult(_Frozen):
    """One finding of one rule. A rule may return several, for example one per attribute.

    Build results with :meth:`passed`, :meth:`failed` or :meth:`unresolved`.
    """

    rule: RuleId
    status: RuleStatus
    code: Annotated[str, Field(min_length=1)]
    """Stable machine code, ``<rule>.<snake_case>``, such as ``R5.attribute_mismatch``."""
    detail: Annotated[str, Field(min_length=1)]
    """One plain sentence for a person, naming the values compared."""
    evidence: tuple[Evidence, ...] = ()
    subject: str | None = None
    """What the result is about when a rule reports several, such as an attribute key
    or a review-note number."""
    inputs: dict[str, str] = Field(default_factory=dict[str, str])
    """What the rule examined, such as ``{"po_revision": "3", "submittal_revision": "B"}``.
    Shown in the proof trace."""
    handoff: HandoffHint | None = None

    @model_validator(mode="after")
    def _check_contract(self) -> Self:
        match = _CODE_RE.match(self.code)
        if match is None:
            raise ValueError(f"code {self.code!r} must look like 'R5.attribute_mismatch'")
        if match.group(1) != self.rule.value:
            raise ValueError(f"code {self.code!r} does not belong to rule {self.rule.value}")
        if self.status is not RuleStatus.UNRESOLVED and not self.evidence:
            raise ValueError(f"a {self.status.value} result for {self.rule.value} needs evidence")
        if self.status is RuleStatus.PASS and self.handoff is not None:
            raise ValueError("a passing result has nobody to hand off to")
        return self

    @classmethod
    def passed(
        cls,
        rule: RuleId,
        *,
        code: str,
        detail: str,
        evidence: NonEmptyEvidence,
        subject: str | None = None,
        inputs: Mapping[str, str] | None = None,
    ) -> RuleResult:
        """The rule is satisfied, and ``evidence`` shows it."""
        return cls(
            rule=rule,
            status=RuleStatus.PASS,
            code=code,
            detail=detail,
            evidence=tuple(evidence),
            subject=subject,
            inputs=dict(inputs or {}),
        )

    @classmethod
    def failed(
        cls,
        rule: RuleId,
        *,
        code: str,
        detail: str,
        evidence: NonEmptyEvidence,
        subject: str | None = None,
        inputs: Mapping[str, str] | None = None,
        handoff: HandoffHint | None = None,
    ) -> RuleResult:
        """The rule is violated, and ``evidence`` shows it."""
        return cls(
            rule=rule,
            status=RuleStatus.FAIL,
            code=code,
            detail=detail,
            evidence=tuple(evidence),
            subject=subject,
            inputs=dict(inputs or {}),
            handoff=handoff,
        )

    @classmethod
    def unresolved(
        cls,
        rule: RuleId,
        *,
        code: str,
        detail: str,
        evidence: Iterable[Evidence] = (),
        subject: str | None = None,
        inputs: Mapping[str, str] | None = None,
        handoff: HandoffHint | None = None,
    ) -> RuleResult:
        """The evidence is missing, ambiguous or unreadable. Never read as a pass."""
        return cls(
            rule=rule,
            status=RuleStatus.UNRESOLVED,
            code=code,
            detail=detail,
            evidence=tuple(evidence),
            subject=subject,
            inputs=dict(inputs or {}),
            handoff=handoff,
        )

    def to_finding(self) -> Finding:
        """The envelope form of this result (SPEC §8)."""
        return Finding(
            rule=self.rule.value,
            status=self.status,
            detail=self.detail,
            code=self.code,
            evidence=list(self.evidence),
        )
