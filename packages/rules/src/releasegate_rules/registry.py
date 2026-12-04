"""Registry of release rules and the evaluation that builds the proof trace.

Evaluation runs every registered rule in R1 to R10 order. Whatever goes wrong inside a
rule, the outcome is ``unresolved`` with a framework code, never ``pass``:

* ``Rn.rule_error``: the rule raised an exception. The other rules still run.
* ``Rn.no_result``: the rule returned no results.
* ``Rn.invalid_result``: the rule returned something other than its own results.
* ``Rn.not_registered``: no rule is registered for that id.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator
from typing import Final

from releasegate_core.enums import RuleId
from releasegate_rules.context import RuleContext
from releasegate_rules.result import RuleResult, rule_code
from releasegate_rules.rule import RULE_TITLES, Rule
from releasegate_rules.trace import ProofTrace, TraceEntry

logger = logging.getLogger(__name__)

RULE_ERROR: Final = "rule_error"
NO_RESULT: Final = "no_result"
INVALID_RESULT: Final = "invalid_result"
NOT_REGISTERED: Final = "not_registered"


class RuleRegistry:
    """The rules one evaluation runs, keyed by rule id."""

    def __init__(self, rules: Iterable[Rule] = ()) -> None:
        self._rules: dict[RuleId, Rule] = {}
        for rule in rules:
            self.register(rule)

    def register(self, rule: Rule) -> None:
        """Add ``rule``. Each id may be registered once."""
        rule_id: object = getattr(rule, "id", None)
        if not isinstance(rule_id, RuleId):
            raise TypeError(f"{type(rule).__name__} must set id to a RuleId")
        if rule_id in self._rules:
            raise ValueError(f"a rule is already registered for {rule_id.value}")
        self._rules[rule_id] = rule

    def get(self, rule_id: RuleId) -> Rule | None:
        return self._rules.get(rule_id)

    @property
    def ids(self) -> list[RuleId]:
        """Registered rule ids, in R1 to R10 order."""
        return [rule_id for rule_id in RuleId if rule_id in self._rules]

    def __contains__(self, rule_id: object) -> bool:
        return rule_id in self._rules

    def __len__(self) -> int:
        return len(self._rules)

    def __iter__(self) -> Iterator[Rule]:
        return (self._rules[rule_id] for rule_id in self.ids)

    def evaluate(self, ctx: RuleContext) -> ProofTrace:
        """Run every rule against ``ctx`` and return the proof trace for R1 to R10."""
        entries: list[TraceEntry] = []
        for rule_id in RuleId:
            rule = self._rules.get(rule_id)
            results = _not_registered(rule_id) if rule is None else run_rule(rule, ctx)
            entries.append(TraceEntry(rule=rule_id, title=RULE_TITLES[rule_id], results=results))
        return ProofTrace(entries=tuple(entries))


def run_rule(rule: Rule, ctx: RuleContext) -> tuple[RuleResult, ...]:
    """Evaluate one rule, turning anything other than its own results into ``unresolved``."""
    try:
        produced: list[object] = list(rule.evaluate(ctx))
    except Exception as exc:
        # Log the rule and the exception type only: messages may quote document text.
        logger.warning(
            "rule raised an exception",
            extra={"rule": rule.id.value, "error": type(exc).__name__},
        )
        return (
            RuleResult.unresolved(
                rule.id,
                code=rule_code(rule.id, RULE_ERROR),
                detail=(
                    f"{rule.id.value} could not be evaluated because the check raised "
                    f"{type(exc).__name__}, so nothing was decided."
                ),
                inputs={"error": type(exc).__name__},
            ),
        )
    if not produced:
        return (
            RuleResult.unresolved(
                rule.id,
                code=rule_code(rule.id, NO_RESULT),
                detail=f"{rule.id.value} returned no result, so it is not treated as passing.",
            ),
        )
    own = [item for item in produced if isinstance(item, RuleResult) and item.rule is rule.id]
    if len(own) != len(produced):
        return (
            RuleResult.unresolved(
                rule.id,
                code=rule_code(rule.id, INVALID_RESULT),
                detail=(
                    f"{rule.id.value} returned results that are not its own, "
                    "so none of them are used."
                ),
            ),
        )
    return tuple(own)


def _not_registered(rule_id: RuleId) -> tuple[RuleResult, ...]:
    return (
        RuleResult.unresolved(
            rule_id,
            code=rule_code(rule_id, NOT_REGISTERED),
            detail=f"{rule_id.value} was not evaluated because no check is registered for it.",
        ),
    )
