"""R1: the controlling PO revision is identified and executed (SPEC §6).

**Fails** when the latest revision on file is unsigned, or when it puts the order on
hold or cancels it. An unsigned latest revision means the supplier is bound only by an
earlier one, whose configuration may no longer be what the buyer wants.

**Unresolved** when no PO is on file, when the revision order or the execution status
is unclear (tool 2's ambiguities), or when the signature block was read below the
policy's OCR threshold.

**Passes** only when the latest revision is known, signed by both parties, and neither
on hold nor cancelled.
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
                    ("signature block", latest.executed),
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
        evidence = collect_evidence(
            [latest.revision.evidence] if latest else [],
            [latest.executed.evidence] if latest and latest.executed else [],
            [latest.status.evidence] if latest and latest.status else [],
        )
        if (
            latest is None
            or latest.executed is None
            or not latest.executed.value
            or evidence is None
        ):
            # Tool 2 reports an unread signature as an ambiguity, so this is a safeguard.
            return [
                self.unresolved(
                    code="R1.execution_unknown",
                    detail=f"Whether the latest revision of {number} is signed is not known.",
                    inputs=inputs,
                )
            ]
        return [
            self.passed(
                code="R1.latest_executed",
                detail=f"Revision {latest.revision.value} of {number} is the latest on file "
                "and is signed by both parties; no hold or cancellation is recorded.",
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
        executed = latest.executed
        if executed is not None and not executed.value:
            earlier = po.controlling.revision.value if po.controlling else None
            bound = (
                f"the supplier is bound only by revision {earlier}"
                if earlier
                else "no revision is signed"
            )
            results.append(
                self.failed(
                    code="R1.latest_unsigned",
                    detail=f"Revision {label} of {number} is not signed by both parties, "
                    f"so {bound}.",
                    evidence=(executed.evidence, latest.revision.evidence),
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason=f"Revision {label} of {number} is unsigned.",
                        evidence_needed=f"Revision {label} of {number} signed by both parties.",
                    ),
                )
            )
        return results
