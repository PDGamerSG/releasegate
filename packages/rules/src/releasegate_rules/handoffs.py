"""Hand-offs: who must act on each failing or unresolved rule, and what would settle it.

Every ``blocked`` and ``needs_human`` decision names a role, the reason and the exact
evidence needed (AGENTS.md, principle 5). A rule's own :class:`HandoffHint` is used when
it gave one. A result without a hint, such as a rule that is not registered yet or that
raised, gets the rule's default owner and a question filled from the result's inputs.

Order: failing results first, then unresolved ones, each in R1 to R10 order and in the
order the rule reported them, so the first hand-off is the action that unblocks the
package. Hand-offs asking the same role for the same evidence with the same question
are merged; the first is kept.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from typing import Final, NamedTuple

from releasegate_core.enums import Role, RuleId, RuleStatus
from releasegate_core.evidence import Evidence, Handoff
from releasegate_rules.decision import ConfidenceHold, Decision
from releasegate_rules.result import RuleResult
from releasegate_rules.rule import RULE_TITLES
from releasegate_rules.trace import ProofTrace

CONFIDENCE_RULE: Final = "confidence"
"""The ``rule`` of the finding and hand-off for a ready decision held for low confidence."""


class RuleOwner(NamedTuple):
    """Who settles a rule by default, what they must supply and what to ask them."""

    role: Role
    evidence_needed: str
    question: str


DEFAULT_OWNERS: Final[dict[RuleId, RuleOwner]] = {
    RuleId.R1: RuleOwner(
        Role.BUYER,
        "The executed latest revision of {po_number}, with its signature page.",
        "Which revision of {po_number} is executed and in force for {package}?",
    ),
    RuleId.R2: RuleOwner(
        Role.DOCUMENT_CONTROLLER,
        "The latest revision of {submittal_number} and the review stamp that names it.",
        "Which revision of {submittal_number} was last reviewed for {package}?",
    ),
    RuleId.R3: RuleOwner(
        Role.ENGINEER_OF_RECORD,
        "A legible review stamp on {reviewed_revision} of {submittal_number}, showing its "
        "disposition.",
        "Which disposition applies to {reviewed_revision} of {submittal_number}?",
    ),
    RuleId.R4: RuleOwner(
        Role.ENGINEER_OF_RECORD,
        "Written closure of every release-blocking review note on {submittal_number} by an "
        "authorized party.",
        "Are all release-blocking review notes on {submittal_number} closed?",
    ),
    RuleId.R5: RuleOwner(
        Role.ENGINEER_OF_RECORD,
        "Every release-critical attribute of {package} on both the controlling purchase "
        "order and the approved submittal.",
        "Do the controlling purchase order and the approved submittal for {package} agree "
        "on every release-critical attribute?",
    ),
    RuleId.R6: RuleOwner(
        Role.PROJECT_MANAGER,
        "The authority matrix and any delegation in force on the date the approval of "
        "{package} was signed.",
        "Was the approver of {package} authorized for this role, scope and value on the "
        "signature date?",
    ),
    RuleId.R7: RuleOwner(
        Role.PROJECT_ENGINEER,
        "Every addendum or specification change issued after the approval of {package}, "
        "with the packages it affects.",
        "Has an addendum or specification change issued after the approval affected {package}?",
    ),
    RuleId.R8: RuleOwner(
        Role.PROCUREMENT_MANAGER,
        "Confirmation of the price and of any deposit the project policy requires for {package}.",
        "Are the price and the deposit for {package} confirmed?",
    ),
    RuleId.R9: RuleOwner(
        Role.OWNER_REPRESENTATIVE,
        "The written early or partial release authorization for {package}, with its scope, "
        "validity and signer.",
        "Which scope of {package} is authorized for early release, until when, and by whom?",
    ),
    RuleId.R10: RuleOwner(
        Role.DOCUMENT_CONTROLLER,
        "A source document for every prerequisite of {package}.",
        "Which documents support each prerequisite of {package}?",
    ),
}
"""The default owner of each rule (SPEC §6), for results that carry no hint."""

_DEFAULTS: Final = {
    "po_number": "the purchase order",
    "submittal_number": "the submittal",
    "reviewed_revision": "the reviewed revision",
}


class _Fill(dict[str, str]):
    def __missing__(self, key: str) -> str:
        return f"the {key.replace('_', ' ')}"


def _fill(template: str, package_id: str, inputs: Mapping[str, str]) -> str:
    values = _Fill(_DEFAULTS)
    values.update({k: v for k, v in inputs.items() if v.strip()})
    values["package"] = package_id
    if "reviewed_revision" in inputs and inputs["reviewed_revision"].strip():
        values["reviewed_revision"] = f"revision {inputs['reviewed_revision']}"
    return template.format_map(values)


def handoff_for(result: RuleResult, *, package_id: str, due_date: date | None = None) -> Handoff:
    """The hand-off for one failing or unresolved result."""
    if result.status is RuleStatus.PASS:
        raise ValueError(f"a passing {result.rule.value} result has nobody to hand off to")
    owner = DEFAULT_OWNERS[result.rule]
    question = f"{RULE_TITLES[result.rule]}: {_fill(owner.question, package_id, result.inputs)}"
    if result.handoff is not None:
        handoff = result.handoff.to_handoff(result.rule, due_date)
        if handoff.question is None:
            # The rule named who and what; the rule's question template says what to ask.
            handoff = handoff.model_copy(update={"question": question})
        return handoff
    return Handoff(
        role=owner.role,
        reason=result.detail,
        evidence_needed=_fill(owner.evidence_needed, package_id, result.inputs),
        question=question,
        rule=result.rule.value,
        due_date=due_date,
    )


def merge_handoffs(handoffs: Iterable[Handoff]) -> list[Handoff]:
    """Drop hand-offs asking the same role for the same evidence with the same question."""
    kept: dict[tuple[Role, str, str | None], Handoff] = {}
    for handoff in handoffs:
        kept.setdefault((handoff.role, handoff.evidence_needed, handoff.question), handoff)
    return list(kept.values())


def build_handoffs(
    trace: ProofTrace, decision: Decision, *, package_id: str, due_date: date | None = None
) -> list[Handoff]:
    """Every hand-off a decision needs, the action that unblocks the package first.

    A ready or partially ready decision needs none. ``due_date``, when the release
    window gives one, is set on every hand-off.
    """
    if not decision.failing and not decision.unresolved:
        return []
    ordered = [
        *(r for r in trace.results if r.status is RuleStatus.FAIL),
        *(r for r in trace.results if r.status is RuleStatus.UNRESOLVED),
    ]
    return merge_handoffs(handoff_for(r, package_id=package_id, due_date=due_date) for r in ordered)


def where(evidence: Evidence) -> str:
    """A short, human location for a citation, such as ``po-alpha-1001-r3 page 2``."""
    name = evidence.doc_id or evidence.source or "the cited source"
    if evidence.page is not None:
        return f"{name} page {evidence.page}"
    if evidence.row is not None:
        sheet = f" sheet {evidence.sheet}" if evidence.sheet else ""
        return f"{name}{sheet} row {evidence.row}"
    if evidence.locator:
        return f"{name} ({evidence.locator})"
    return name


def confidence_handoff(
    hold: ConfidenceHold,
    weakest: Evidence | None,
    *,
    package_id: str,
    due_date: date | None = None,
) -> Handoff:
    """Ask for the weakest evidence behind a ready decision held for low confidence."""
    reason = (
        f"Every rule passes for {package_id}, but the evidence confidence "
        f"{hold.confidence:.2f} is below the policy floor {hold.floor:.2f}."
    )
    if weakest is None:
        return Handoff(
            role=Role.DOCUMENT_CONTROLLER,
            reason=reason,
            evidence_needed=f"Native or clearer copies of the documents behind {package_id}.",
            question=f"Can a person confirm the values read for {package_id}?",
            rule=CONFIDENCE_RULE,
            due_date=due_date,
        )
    place = where(weakest)
    return Handoff(
        role=Role.DOCUMENT_CONTROLLER,
        reason=reason,
        evidence_needed=f"A native or clearer copy of {place}, or a person's confirmation "
        "of the values read from it.",
        question=f'Does {place} read "{weakest.quote}"?',
        rule=CONFIDENCE_RULE,
        due_date=due_date,
    )


__all__ = [
    "CONFIDENCE_RULE",
    "DEFAULT_OWNERS",
    "RuleOwner",
    "build_handoffs",
    "confidence_handoff",
    "handoff_for",
    "merge_handoffs",
    "where",
]
