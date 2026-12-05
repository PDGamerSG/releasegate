"""Specialist outputs as the rules read them.

A rule reads the output of tools 2 to 5 from the context when the orchestrator has run
them. When it has not, the rule computes the output itself: tools 2 to 5 are
deterministic and read only the records and the policy already in the context, so the
answer is the same.

An output must describe the package and the moment the context describes. One for
another package, project or ``as_of`` raises :class:`StaleOutputError`, and one of the
wrong type raises ``TypeError`` (:meth:`RuleContext.output`). Either way the registry
records the rule as ``unresolved``, never ``pass``.
"""

from __future__ import annotations

from releasegate_core.enums import ToolName
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import ControllingRecords, resolve_controlling_records


class StaleOutputError(ValueError):
    """A specialist output describes another package, project or moment."""


def _current[T: ControllingRecords](tool: ToolName, found: T, ctx: RuleContext) -> T:
    records = ctx.records
    if (
        found.project_id != records.project_id
        or found.package_id != records.package_id
        or found.as_of != records.as_of
    ):
        raise StaleOutputError(
            f"{tool.value} output describes {found.project_id}/{found.package_id} as of "
            f"{found.as_of.isoformat()}, not {records.project_id}/{records.package_id} as of "
            f"{records.as_of.isoformat()}"
        )
    return found


def controlling_records(ctx: RuleContext) -> ControllingRecords:
    """Tool 2's output for the package in ``ctx``."""
    tool = ToolName.RESOLVE_CONTROLLING_RECORDS
    found = ctx.output(tool, ControllingRecords)
    if found is None:
        return resolve_controlling_records(ctx.records, ctx.policy)
    return _current(tool, found, ctx)


def low_confidence(confidence: float, ctx: RuleContext) -> bool:
    """A value read below the policy's OCR threshold is not trusted for a decision."""
    return confidence < ctx.policy.confidence.min_ocr_confidence
