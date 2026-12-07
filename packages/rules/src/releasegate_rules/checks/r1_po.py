"""R1: the controlling PO revision is identified and executed (SPEC §6).

**Fails** when the latest revision on file is unsigned, or when it puts the order on
hold or cancels it. An unsigned latest revision means the supplier is bound only by an
earlier one, whose configuration may no longer be what the buyer wants.

**Unresolved** when no PO is on file, when the revision order or the execution status
is unclear (tool 2's ambiguities), or when the signature block was read below the
policy's OCR threshold.

**Passes** only when the latest revision is known, execution is established, and the
order is neither on hold nor cancelled.
"""

from __future__ import annotations

import re

from releasegate_core.enums import Role, RuleId
from releasegate_core.records import PoStatus
from releasegate_rules.checks.inputs import controlling_records, low_confidence
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import PoResolution, ResolutionStatus
from releasegate_rules.result import HandoffHint, RuleResult, collect_evidence
from releasegate_rules.rule import Rule

_CODE = re.compile(r"^[a-z][a-z0-9_]*$")


class ControllingPoExecuted(Rule):
    id = RuleId.R1

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        po = controlling_records(ctx).po
        if po.status is ResolutionStatus.MISSING:
            return [
                self.unresolved(
                    code="R1.po_missing",
                    detail="No purchase order for the package is on file as of "
                    f"{ctx.as_of_date}, so the controlling revision cannot be identified.",
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason="No purchase order for the package is on file.",
                        evidence_needed="Every revision of the purchase order, with its "
                        "signature page.",
                    ),
                )
            ]
        results: list[RuleResult] = []
        latest = po.latest
        execution = latest.execution if latest else None
        number = po.po_number or "the purchase order"
        inputs = {"po_number": number}
        if latest is not None:
            label = latest.revision.value
            inputs["latest_revision"] = label
            inputs["controlling_revision"] = (
                po.controlling.revision.value if po.controlling else "none"
            )
            shaky = [
                (field, value)
                for field, value in (
                    ("revision label", latest.revision),
                    ("execution evidence", execution),
                    ("status", latest.status),
                )
                if value is not None and low_confidence(value.confidence, ctx)
            ]
            if shaky:
                field, value = shaky[0]
                results.append(
                    self.unresolved(
                        code="R1.low_confidence",
                        detail=f"The {field} of revision {label} of {number} was read with "
                        f"confidence {value.confidence:.2f}, below the policy threshold "
                        f"{ctx.policy.confidence.min_ocr_confidence:.2f}.",
                        evidence=[v.evidence for _, v in shaky],
                        inputs=inputs,
                        handoff=HandoffHint(
                            role=Role.DOCUMENT_CONTROLLER,
                            reason=f"The {field} of revision {label} could not be read reliably.",
                            evidence_needed=f"A clear copy of revision {label} of {number}, "
                            "with the revision label and signature page visible.",
                        ),
                    )
                )
            else:
                results += self._stopped_or_unsigned(po, number, inputs)
        for ambiguity in po.ambiguities:
            name = ambiguity.code if _CODE.match(ambiguity.code) else "po_ambiguous"
            results.append(
                self.unresolved(
                    code=f"R1.{name}",
                    detail=ambiguity.detail[0].upper() + ambiguity.detail[1:] + ".",
                    evidence=ambiguity.evidence,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason=ambiguity.detail,
                        evidence_needed=ambiguity.question,
                        question=ambiguity.question,
                    ),
                )
            )
        if results:
            return results
        if latest is None or execution is None or not execution.value:
            # Tool 2 reports an unread signature as an ambiguity, so this is a safeguard.
            return [
                self.unresolved(
                    code="R1.execution_unknown",
                    detail=f"Whether the latest revision of {number} is signed is not known.",
                    evidence=[latest.revision.evidence] if latest else [],
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason=f"Execution of {number} could not be established.",
                        evidence_needed=f"The executed copy of the latest revision of {number}.",
                    ),
                )
            ]
        signatures = [s.evidence for s in latest.party_signatures if s.value]
        basis = (
            "buyer and supplier signatures"
            if execution.evidence in signatures
            else f"execution status ({execution.evidence.quote!r})"
        )
        evidence = collect_evidence(
            [latest.revision.evidence, execution.evidence],
            [latest.revision_date.evidence] if latest.revision_date else [],
            signatures,
            [latest.status.evidence] if latest.status else [],
        )
        assert evidence is not None
        return [
            self.passed(
                code="R1.latest_executed",
                detail=f"Revision {latest.revision.value} of {number} is the latest on file. "
                f"Execution is established by {basis}.",
                evidence=evidence,
                inputs=inputs,
            )
        ]

    def _stopped_or_unsigned(
        self, po: PoResolution, number: str, inputs: dict[str, str]
    ) -> list[RuleResult]:
        latest = po.latest
        assert latest is not None
        label = latest.revision.value
        results: list[RuleResult] = []
        stopped = po.stopped
        if stopped is not None and latest.status is not None:
            word = "on hold" if stopped is PoStatus.ON_HOLD else "cancelled"
            results.append(
                self.failed(
                    code=f"R1.po_{stopped.value}",
                    detail=f"Revision {label} of {number} puts the order {word}.",
                    evidence=(latest.status.evidence, latest.revision.evidence),
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason=f"{number} is {word}.",
                        evidence_needed=f"A signed revision of {number} that lifts the hold "
                        "or reinstates the order.",
                    ),
                )
            )
        executed = latest.execution
        if executed is not None and not executed.value:
            earlier = po.controlling.revision.value if po.controlling else None
            bound = (
                f"the supplier is bound only by revision {earlier}"
                if earlier
                else "no revision on file establishes execution"
            )
            unsigned = [
                party
                for party, signature in (
                    ("buyer", latest.buyer_signature),
                    ("supplier", latest.supplier_signature),
                )
                if signature is not None and not signature.value
            ]
            missing = " and ".join(unsigned) or "buyer and supplier"
            evidence = collect_evidence(
                [executed.evidence, latest.revision.evidence],
                [s.evidence for s in latest.party_signatures],
            )
            assert evidence is not None
            results.append(
                self.failed(
                    code="R1.latest_unsigned",
                    detail=f"Revision {label} of {number} is not signed by both parties, "
                    f"so {bound}.",
                    evidence=evidence,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason=f"Revision {label} of {number} lacks the {missing} signature.",
                        evidence_needed=f"Revision {label} of {number} with the {missing} "
                        "signature evidence.",
                    ),
                )
            )
        return results
