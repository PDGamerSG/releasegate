"""Specialist outputs as the rules read them.

A rule reads tool 2's output from the context when the orchestrator has run it. When it
has not, the rule resolves the controlling records itself: tool 2 is deterministic and
reads only the records and the policy already in the context, so the answer is the same.
"""

from __future__ import annotations

from releasegate_core.enums import ToolName
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import ControllingRecords, resolve_controlling_records


def controlling_records(ctx: RuleContext) -> ControllingRecords:
    """Tool 2's output for the package in ``ctx``."""
    found = ctx.output(ToolName.RESOLVE_CONTROLLING_RECORDS, ControllingRecords)
    return found if found is not None else resolve_controlling_records(ctx.records, ctx.policy)


def low_confidence(confidence: float, ctx: RuleContext) -> bool:
    """A value read below the policy's OCR threshold is not trusted for a decision."""
    return confidence < ctx.policy.confidence.min_ocr_confidence
