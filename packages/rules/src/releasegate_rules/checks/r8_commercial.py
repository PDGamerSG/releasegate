"""R8: commercial prerequisites, when the project policy requires them (SPEC §6).

Two prerequisites are checked, each by its own policy setting:
``commercial.require_confirmed_price`` and ``commercial.require_deposit``. Each gives one
result, with the prerequisite as its subject.

**Passes** when the policy does not require the prerequisite, citing the policy line
that makes it optional; or when it does and the commercial status confirms it, citing
both the commercial document and the policy line.

**Fails** when the policy requires it and the commercial status says it is not met, or
does not say at all. The SPEC gives R8 no unresolved outcome, so a confirmation read
below the policy's OCR threshold counts as missing too (``*_unverified``): it fails safe,
and the hand-off asks for a legible copy. A missing confirmation is never a pass.
"""

from __future__ import annotations

from dataclasses import dataclass

from releasegate_core.enums import Role, RuleId
from releasegate_core.evidence import Evidence
from releasegate_core.records import Grounded
from releasegate_rules.checks.inputs import low_confidence
from releasegate_rules.context import RuleContext
from releasegate_rules.result import HandoffHint, RuleResult
from releasegate_rules.rule import Rule


@dataclass(frozen=True, slots=True)
class _Prerequisite:
    name: str
    """Code prefix and subject, such as ``price``."""
    setting: str
    met: str
    """Past participle for a pass code, such as ``confirmed``."""
    unmet: str
    """What the document says when it is not met, such as ``not_confirmed``."""
    what: str
    """The prerequisite in words, such as "a confirmed price"."""
    needed: str
    """The evidence that would settle it."""


_PRICE = _Prerequisite(
    name="price",
    setting="commercial.require_confirmed_price",
    met="confirmed",
    unmet="not_confirmed",
    what="a confirmed price",
    needed="Written confirmation of the order price from the supplier or the buyer.",
)
_DEPOSIT = _Prerequisite(
    name="deposit",
    setting="commercial.require_deposit",
    met="paid",
    unmet="not_paid",
    what="a paid deposit",
    needed="A payment record or the supplier's receipt for the deposit.",
)


class CommercialPrerequisitesMet(Rule):
    id = RuleId.R8

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        status = ctx.records.commercial
        return [
            self._check(ctx, _PRICE, status.price_confirmed if status else None),
            self._check(ctx, _DEPOSIT, status.deposit_paid if status else None),
        ]

    def _check(
        self, ctx: RuleContext, item: _Prerequisite, read: Grounded[bool] | None
    ) -> RuleResult:
        required, policy_line = ctx.setting(item.setting)
        inputs = {"required": "true" if required is True else "false"}
        if required is not True:
            return self.passed(
                code=f"R8.{item.name}_not_required",
                detail=f"The project policy does not require {item.what} before release.",
                evidence=(policy_line,),
                subject=item.name,
                inputs=inputs,
            )
        if read is None:
            return self.failed(
                code=f"R8.{item.name}_missing",
                detail=f"The project policy requires {item.what} before release, and no "
                "commercial record on file states it.",
                evidence=(policy_line,),
                subject=item.name,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.BUYER,
                    reason=f"The policy requires {item.what}, and none is on file.",
                    evidence_needed=item.needed,
                ),
            )
        cited: tuple[Evidence, Evidence] = (read.evidence, policy_line)
        inputs["read"] = "true" if read.value else "false"
        if low_confidence(read.confidence, ctx):
            return self.failed(
                code=f"R8.{item.name}_unverified",
                detail=f"The project policy requires {item.what}, and the commercial record "
                f"was read with confidence {read.confidence:.2f}, below the policy threshold "
                f"{ctx.policy.confidence.min_ocr_confidence:.2f}, so it is treated as missing.",
                evidence=cited,
                subject=item.name,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.DOCUMENT_CONTROLLER,
                    reason=f"Whether the order has {item.what} could not be read reliably.",
                    evidence_needed=f"A legible copy of {read.evidence.doc_id or 'the record'}, "
                    f"or: {item.needed[0].lower()}{item.needed[1:]}",
                ),
            )
        if not read.value:
            return self.failed(
                code=f"R8.{item.name}_{item.unmet}",
                detail=f"The project policy requires {item.what}, and the commercial record "
                f"says it is {item.unmet.replace('_', ' ')}.",
                evidence=cited,
                subject=item.name,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.BUYER,
                    reason=f"The order does not yet have {item.what}.",
                    evidence_needed=item.needed,
                ),
            )
        return self.passed(
            code=f"R8.{item.name}_{item.met}",
            detail=f"The project policy requires {item.what}, and the commercial record "
            f"shows it is {item.met}.",
            evidence=cited,
            subject=item.name,
            inputs=inputs,
        )
