"""R5: the approved submittal shows the configuration the controlling PO buys (SPEC §6).

Tool 3 (``match_configuration``) compares each attribute of the package type's catalog
between the controlling PO revision and the reviewed submittal revision, after
normalizing units, and finds the PO changes made after the approval date. Only
release-critical attributes, as the catalog and the policy define them, decide R5. The
rule reports one result per release-critical attribute stated on either side, and one
per PO change made after approval.

**Fails** when a release-critical attribute differs, or when a PO revision made after
the approval changed or added a release-critical attribute that the approved submittal
does not show (adversarial case 1).

**Unresolved** when there is no executed PO revision or no reviewed submittal revision;
when a release-critical attribute is missing on either side, cannot be read, or is
worded differently enough to need a person; when a compared value was read below the
policy's OCR threshold; or when no release-critical attribute is stated on both sides.

**Passes** for each release-critical attribute that matches, citing both sides, for a
change after approval that the submittal already covers, and for a change to an
attribute that is not release-critical (adversarial case 2).
"""

from __future__ import annotations

from releasegate_core.enums import Role, RuleId, RuleStatus
from releasegate_core.evidence import Evidence
from releasegate_rules.checks.inputs import configuration_match, low_confidence
from releasegate_rules.configuration import (
    AttributeComparison,
    AttributeStatus,
    ChangeKind,
    ConfigurationMatch,
    PoChange,
    SideValue,
)
from releasegate_rules.context import RuleContext
from releasegate_rules.result import HandoffHint, RuleResult, collect_evidence
from releasegate_rules.rule import Rule


def _shown(side: SideValue) -> str:
    if side.value is not None:
        return side.value
    if side.text is not None:
        return repr(side.text)
    return "not stated"


def _sentence(text: str) -> str:
    return f"{text[0].upper()}{text[1:]}."


def _shaky(sides: list[SideValue], ctx: RuleContext) -> list[SideValue]:
    return [s for s in sides if s.stated and low_confidence(s.confidence, ctx)]


class ConfigurationMatches(Rule):
    id = RuleId.R5

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        match = configuration_match(ctx)
        if match.po is None or match.submittal is None:
            return self._not_comparable(match)
        inputs = {
            "po_revision": match.po.revision,
            "submittal_revision": match.submittal.revision,
            "approval_date": match.approval_date.isoformat() if match.approval_date else "unknown",
            "po_at_approval": match.po_at_approval.revision if match.po_at_approval else "none",
            "changes_checked": "yes" if match.changes_checked else "no",
        }
        changed = {c.key for c in match.blocking_changes}
        results = [
            self._attribute(c, inputs, ctx)
            for c in match.critical
            if c.status is not AttributeStatus.NOT_STATED and c.key not in changed
        ]
        by_key = {c.key: c for c in match.comparisons}
        for change in match.changes_after_approval:
            found = self._change(change, by_key.get(change.key), match, inputs, ctx)
            if found is not None:
                results.append(found)
        if not match.compared and all(r.status is RuleStatus.PASS for r in results):
            results.append(
                self.unresolved(
                    code="R5.not_compared",
                    detail=f"No release-critical attribute is stated on both PO Rev "
                    f"{match.po.revision} and submittal Rev {match.submittal.revision}, so the "
                    "configuration cannot be compared.",
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason="No release-critical attribute is stated on both the PO and "
                        "the submittal.",
                        evidence_needed=f"The configuration pages of PO Rev {match.po.revision} "
                        f"and submittal Rev {match.submittal.revision}.",
                        question="Do the PO and the submittal on file include their rating "
                        "and configuration pages?",
                    ),
                )
            )
        return results

    def _not_comparable(self, match: ConfigurationMatch) -> list[RuleResult]:
        results: list[RuleResult] = []
        if match.po is None:
            results.append(
                self.unresolved(
                    code="R5.no_executed_po",
                    detail="No executed PO revision is identified, so there is nothing to "
                    "compare the submittal with.",
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason="No executed purchase order revision is on file.",
                        evidence_needed="The executed purchase order revision for the package, "
                        "with its configuration pages.",
                    ),
                )
            )
        if match.submittal is None:
            results.append(
                self.unresolved(
                    code="R5.no_approved_submittal",
                    detail="No submittal revision has a review stamp, so no approved "
                    "configuration is on file.",
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason="No reviewed submittal revision is on file.",
                        evidence_needed="The stamped submittal for the package, with its "
                        "configuration pages.",
                    ),
                )
            )
        return results

    def _attribute(
        self, c: AttributeComparison, inputs: dict[str, str], ctx: RuleContext
    ) -> RuleResult:
        po, sub = c.po, c.submittal
        own = {
            **inputs,
            "attribute": c.key,
            "comparison": c.mode.value,
            "po_value": _shown(po),
            "submittal_value": _shown(sub),
        }
        detail = _sentence(c.detail)
        label = c.label.lower()
        if c.status in {AttributeStatus.MATCH, AttributeStatus.MISMATCH} and (
            shaky := _shaky([po, sub], ctx)
        ):
            return self._low_confidence(shaky, c.label, c.evidence, c.key, own, ctx)
        evidence = collect_evidence(c.evidence)
        decided = c.status in {AttributeStatus.MATCH, AttributeStatus.MISMATCH}
        if decided and evidence is None:  # Unreachable: both sides are stated, so cited.
            return self.unresolved(
                code="R5.attribute_uncited",
                detail=f"{detail[:-1]}, but the values could not be cited.",
                subject=c.key,
                inputs=own,
            )
        match c.status:
            case AttributeStatus.MATCH if evidence is not None:
                return self.passed(
                    code="R5.attribute_match",
                    detail=detail,
                    evidence=evidence,
                    subject=c.key,
                    inputs=own,
                )
            case AttributeStatus.MISMATCH if evidence is not None:
                return self.failed(
                    code="R5.attribute_mismatch",
                    detail=detail,
                    evidence=evidence,
                    subject=c.key,
                    inputs=own,
                    handoff=HandoffHint(
                        role=Role.ENGINEER_OF_RECORD,
                        reason=f"The approved submittal does not show the {label} the PO buys.",
                        evidence_needed=f"An approved resubmittal showing {label} {_shown(po)} "
                        f"as PO Rev {po.revision} requires, or a PO revision that matches "
                        f"approved submittal Rev {sub.revision}.",
                    ),
                )
            case AttributeStatus.REVIEW:
                return self.unresolved(
                    code="R5.attribute_review",
                    detail=detail,
                    evidence=c.evidence,
                    subject=c.key,
                    inputs=own,
                    handoff=HandoffHint(
                        role=Role.ENGINEER_OF_RECORD,
                        reason=f"The submittal states the {label} in other words than the PO.",
                        evidence_needed=f"A written confirmation that {sub.text!r} meets "
                        f"{po.text!r}, or a revised submittal.",
                        question=f"Does the submittal's {label} ({sub.text!r}) meet the PO "
                        f"requirement ({po.text!r})?",
                    ),
                )
            case AttributeStatus.UNREADABLE:
                side, doc = ("PO", po) if po.problem else ("submittal", sub)
                return self.unresolved(
                    code="R5.attribute_unreadable",
                    detail=detail,
                    evidence=c.evidence,
                    subject=c.key,
                    inputs=own,
                    handoff=HandoffHint(
                        role=Role.BUYER if side == "PO" else Role.DOCUMENT_CONTROLLER,
                        reason=f"The {label} in {side} Rev {doc.revision} cannot be read as one "
                        "value.",
                        evidence_needed=f"A legible statement of the {label} in {side} Rev "
                        f"{doc.revision}.",
                        question=f"What {label} does {side} Rev {doc.revision} state?",
                    ),
                )
            case _:
                return self._missing(c, detail, own)

    def _missing(self, c: AttributeComparison, detail: str, inputs: dict[str, str]) -> RuleResult:
        po, sub = c.po, c.submittal
        label = c.label.lower()
        if not po.stated:
            handoff = HandoffHint(
                role=Role.BUYER,
                reason=f"PO Rev {po.revision} does not state the {label}.",
                evidence_needed=f"The {label} required by PO Rev {po.revision}.",
                question=f"What {label} does PO Rev {po.revision} require?",
            )
        else:
            handoff = HandoffHint(
                role=Role.DOCUMENT_CONTROLLER,
                reason=f"Submittal Rev {sub.revision} does not state the {label}.",
                evidence_needed=f"The sheet of submittal Rev {sub.revision} that shows the "
                f"{label}.",
                question=f"Which sheet of submittal Rev {sub.revision} shows the {label}? If "
                "none does, the supplier must add it.",
            )
        return self.unresolved(
            code="R5.attribute_missing",
            detail=detail,
            evidence=c.evidence,
            subject=c.key,
            inputs=inputs,
            handoff=handoff,
        )

    def _change(
        self,
        change: PoChange,
        comparison: AttributeComparison | None,
        match: ConfigurationMatch,
        inputs: dict[str, str],
        ctx: RuleContext,
    ) -> RuleResult | None:
        own = {
            **inputs,
            "attribute": change.key,
            "change": change.kind.value,
            "po_value_at_approval": _shown(change.before),
            "po_value_now": _shown(change.after),
        }
        subject = f"change.{change.key}"
        if not change.release_critical:
            evidence = collect_evidence(change.evidence)
            if evidence is None:
                return None
            return self.passed(
                code="R5.change_not_critical",
                detail=_sentence(change.detail),
                evidence=evidence,
                subject=subject,
                inputs=own,
            )
        if change.covered:
            evidence = collect_evidence(change.evidence, comparison.evidence if comparison else [])
            if evidence is None:
                return None
            return self.passed(
                code="R5.change_covered",
                detail=_sentence(change.detail),
                evidence=evidence,
                subject=subject,
                inputs=own,
            )
        if not change.blocking:
            return None  # A removed or unreadable change: the attribute comparison decides.
        sub = comparison.submittal if comparison else None
        approval = [match.approval_evidence] if match.approval_evidence else []
        sides = [change.before, change.after, *([sub] if sub else [])]
        if shaky := _shaky(sides, ctx):
            cited = [*change.evidence, *(comparison.evidence if comparison else [])]
            return self._low_confidence(shaky, change.label, cited, subject, own, ctx)
        evidence = collect_evidence(
            change.evidence, [sub.evidence] if sub and sub.evidence else [], approval
        )
        if evidence is None:
            return None  # Unreachable: a blocking change states the new PO value.
        words = (
            f"changed from {_shown(change.before)} to {_shown(change.after)}"
            if change.kind is ChangeKind.CHANGED
            else f"added as {_shown(change.after)}"
        )
        when = (
            f"the {match.approval_date.isoformat()} approval"
            if match.approval_date
            else "the approval"
        )
        shown = f"shows {_shown(sub)}" if sub and sub.stated else "does not state it"
        sub_rev = sub.revision if sub else inputs["submittal_revision"]
        label = change.label.lower()
        return self.failed(
            code="R5.changed_after_approval",
            detail=f"{change.label} {words} by PO Rev {change.after.revision} after {when}; "
            f"approved submittal Rev {sub_rev} {shown}, so the change is not covered and "
            "needs a new approval.",
            evidence=evidence,
            subject=subject,
            inputs=own,
            handoff=HandoffHint(
                role=Role.ENGINEER_OF_RECORD,
                reason=f"The {label} changed in PO Rev {change.after.revision} after the "
                "submittal was approved.",
                evidence_needed=f"An approved resubmittal showing {label} "
                f"{_shown(change.after)} as PO Rev {change.after.revision} requires, or a PO "
                f"revision that matches approved submittal Rev {sub_rev}.",
            ),
        )

    def _low_confidence(
        self,
        shaky: list[SideValue],
        label: str,
        evidence: list[Evidence],
        subject: str,
        inputs: dict[str, str],
        ctx: RuleContext,
    ) -> RuleResult:
        first = shaky[0]
        docs = ", ".join(dict.fromkeys(s.doc_id for s in shaky))
        return self.unresolved(
            code="R5.low_confidence",
            detail=f"The {label.lower()} in {first.doc_id} (Rev {first.revision}) was read as "
            f"{_shown(first)} with confidence {first.confidence:.2f}, below the policy "
            f"threshold {ctx.policy.confidence.min_ocr_confidence:.2f}.",
            evidence=evidence,
            subject=subject,
            inputs=inputs,
            handoff=HandoffHint(
                role=Role.DOCUMENT_CONTROLLER,
                reason=f"The {label.lower()} could not be read reliably.",
                evidence_needed=f"A clear copy or the native file of {docs}.",
                question=f"What {label.lower()} does {first.doc_id} state?",
            ),
        )
