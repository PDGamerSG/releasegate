"""Builders for proof traces with chosen rule outcomes. Every citation is synthetic."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from releasegate_core.enums import Role, RuleId, RuleStatus
from releasegate_core.evidence import Evidence
from releasegate_rules.result import HandoffHint, RuleResult
from releasegate_rules.rule import RULE_TITLES
from releasegate_rules.trace import ProofTrace, TraceEntry

from .conftest import cite


def result(
    rule: RuleId,
    status: RuleStatus,
    *,
    code: str = "scripted",
    evidence: Sequence[Evidence] | None = None,
    inputs: Mapping[str, str] | None = None,
    handoff: HandoffHint | None = None,
    detail: str | None = None,
) -> RuleResult:
    """One result of ``rule``. Pass and fail cite a synthetic PO page unless told otherwise."""
    cited = tuple(evidence) if evidence is not None else (cite(f"{rule.value} evidence"),)
    text = detail or f"{rule.value} is {status.value}"
    full_code = f"{rule.value}.{code}"
    match status:
        case RuleStatus.PASS:
            first, *rest = cited
            return RuleResult.passed(
                rule, code=full_code, detail=text, evidence=(first, *rest), inputs=inputs
            )
        case RuleStatus.FAIL:
            first, *rest = cited
            return RuleResult.failed(
                rule,
                code=full_code,
                detail=text,
                evidence=(first, *rest),
                inputs=inputs,
                handoff=handoff,
            )
        case RuleStatus.UNRESOLVED:
            return RuleResult.unresolved(
                rule,
                code=full_code,
                detail=text,
                evidence=evidence or (),
                inputs=inputs,
                handoff=handoff,
            )


def trace_of(
    statuses: Mapping[RuleId, RuleStatus | Sequence[RuleStatus]] | None = None,
    *,
    extra: Mapping[RuleId, Sequence[RuleResult]] | None = None,
) -> ProofTrace:
    """A trace where each rule has the given statuses, ``pass`` for rules not named.

    ``extra`` replaces the generated results of a rule with the given ones.
    """
    chosen = dict(statuses or {})
    entries: list[TraceEntry] = []
    for rule in RuleId:
        if extra and rule in extra:
            results = tuple(extra[rule])
        else:
            wanted = chosen.get(rule, RuleStatus.PASS)
            sequence = [wanted] if isinstance(wanted, RuleStatus) else list(wanted)
            results = tuple(
                result(rule, status, code=f"scripted_{i}") for i, status in enumerate(sequence)
            )
        entries.append(TraceEntry(rule=rule, title=RULE_TITLES[rule], results=results))
    return ProofTrace(entries=tuple(entries))


def partial_release(scope: str = "Sections 1 and 2 only", sections: str = "1,2") -> RuleResult:
    """An R9 pass that releases only part of the package."""
    return result(
        RuleId.R9,
        RuleStatus.PASS,
        code="partial_release",
        evidence=[cite(scope, doc_id="early-release-swgr-a")],
        inputs={"scope": scope, "sections": sections},
        detail=f"The owner's representative released {scope.lower()}.",
    )


HINT = HandoffHint(
    role=Role.ENGINEER_OF_RECORD,
    reason="The approved submittal shows 3200 A, the PO asks for 4000 A.",
    evidence_needed="An approved resubmittal covering PO revision 3.",
    question="Will you review a resubmittal for revision 3?",
)
