"""``check_release_readiness`` (SPEC §5, tool 6): the release decision for one package.

The service runs tools 2 to 5 on the package records, evaluates every registered rule
R1 to R10 against them under the project policy, aggregates the proof trace into a
decision, computes confidence from the evidence, builds the hand-offs and returns the
``releasegate/1.0`` envelope:

* ``findings`` holds one finding per rule result, in R1 to R10 order (``rule`` is the
  rule id, such as ``"R5"``);
* ``result`` holds the decision, the full proof trace, a summary of each specialist's
  answer, the registered rules, the confidence signals and the hash of the inputs.

Every rule class exported by :mod:`releasegate_rules.checks` is registered, so new rules
take part as soon as they are exported. A rule with no registered check is
``unresolved``, which keeps the package from ``ready``. No model is called: the same
inputs always give the same envelope, apart from ``run_id`` and ``timing_ms``.
"""

from __future__ import annotations

import inspect
import logging
import time
from collections.abc import Callable, Mapping
from typing import Any, Final

from pydantic import BaseModel

from releasegate_core.enums import DecisionStatus, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.policy import Policy
from releasegate_core.records import PackageRecords
from releasegate_core.snapshot import snapshot_hash
from releasegate_rules import checks
from releasegate_rules.authority import AuthorityResult, authority_envelope, check_authority
from releasegate_rules.confidence import Confidence, assess_confidence
from releasegate_rules.configuration import (
    ConfigurationMatch,
    configuration_envelope,
    match_configuration,
)
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import (
    ControllingRecords,
    controlling_envelope,
    resolve_controlling_records,
)
from releasegate_rules.decision import Decision, decide, hold_for_confidence
from releasegate_rules.handoffs import CONFIDENCE_RULE, build_handoffs, confidence_handoff, where
from releasegate_rules.notes import NotesResult, notes_envelope, track_review_notes
from releasegate_rules.partial import apply_partial_release
from releasegate_rules.registry import NOT_REGISTERED, RuleRegistry
from releasegate_rules.rule import RULE_TITLES, Rule
from releasegate_rules.trace import ProofTrace

log = logging.getLogger(__name__)

HOLD_CODE: Final = f"{CONFIDENCE_RULE}.below_floor"


def rule_classes() -> list[type[Rule]]:
    """Every concrete rule class that :mod:`releasegate_rules.checks` exports."""
    found: list[type[Rule]] = []
    for name in checks.__all__:
        candidate: object = getattr(checks, name)
        if (
            isinstance(candidate, type)
            and issubclass(candidate, Rule)
            and not inspect.isabstract(candidate)
        ):
            found.append(candidate)
    return found


def default_registry() -> RuleRegistry:
    """A registry with one instance of every exported rule class."""
    return RuleRegistry(cls() for cls in rule_classes())


# --- Specialists 2 to 5 --------------------------------------------------------------


def run_specialists(
    records: PackageRecords, policy: Policy
) -> tuple[dict[ToolName, BaseModel], list[str]]:
    """Run tools 2 to 5. A tool that raises is left out and reported as a warning; the
    rules that need its answer then resolve it themselves or stay unresolved."""
    outputs: dict[ToolName, BaseModel] = {}
    warnings: list[str] = []

    def attempt(tool: ToolName, run: Callable[[], BaseModel]) -> None:
        try:
            outputs[tool] = run()
        except Exception as exc:
            log.warning(
                "specialist raised", extra={"tool": tool.value, "error": type(exc).__name__}
            )
            warnings.append(
                f"{tool.value} could not run ({type(exc).__name__}); the rules that need "
                "its answer decide without it."
            )

    attempt(
        ToolName.RESOLVE_CONTROLLING_RECORDS, lambda: resolve_controlling_records(records, policy)
    )
    controlling = outputs.get(ToolName.RESOLVE_CONTROLLING_RECORDS)
    if isinstance(controlling, ControllingRecords):
        attempt(
            ToolName.MATCH_CONFIGURATION,
            lambda: match_configuration(records, controlling, policy),
        )
        attempt(ToolName.CHECK_AUTHORITY, lambda: check_authority(records, controlling, policy))
        attempt(
            ToolName.TRACK_REVIEW_NOTES, lambda: track_review_notes(records, controlling, policy)
        )
    return outputs, warnings


def _specialist_envelope(
    tool: ToolName, output: BaseModel, policy: Policy, synthetic: bool
) -> Envelope | None:
    run_id = new_id(IdPrefix.RUN)
    if tool is ToolName.RESOLVE_CONTROLLING_RECORDS and isinstance(output, ControllingRecords):
        return controlling_envelope(output, run_id=run_id, synthetic_data=synthetic)
    if tool is ToolName.MATCH_CONFIGURATION and isinstance(output, ConfigurationMatch):
        return configuration_envelope(output, run_id=run_id, synthetic_data=synthetic)
    if tool is ToolName.CHECK_AUTHORITY and isinstance(output, AuthorityResult):
        return authority_envelope(output, run_id=run_id, synthetic_data=synthetic)
    if tool is ToolName.TRACK_REVIEW_NOTES and isinstance(output, NotesResult):
        return notes_envelope(output, policy, run_id=run_id, synthetic_data=synthetic)
    return None


def specialist_summaries(
    outputs: Mapping[ToolName, BaseModel], policy: Policy, synthetic: bool
) -> dict[str, dict[str, Any]]:
    """Each specialist's status, confidence and summary, without run ids, so a replay of
    the same inputs gives the same summaries."""
    summaries: dict[str, dict[str, Any]] = {}
    for tool in sorted(outputs, key=list(ToolName).index):
        try:
            envelope = _specialist_envelope(tool, outputs[tool], policy, synthetic)
        except Exception as exc:  # a malformed supplied output must not stop the decision
            summaries[tool.value] = {"status": "error", "error": type(exc).__name__}
            continue
        if envelope is None:
            summaries[tool.value] = {"status": "supplied", "kind": type(outputs[tool]).__name__}
            continue
        counts = {status.value: 0 for status in RuleStatus}
        for finding in envelope.findings:
            counts[finding.status.value] += 1
        summaries[tool.value] = {
            "status": envelope.status.value,
            "confidence": envelope.confidence,
            "confidence_basis": envelope.confidence_basis,
            "summary": envelope.summary,
            "findings": counts,
            "handoffs": len(envelope.handoffs),
        }
    return summaries


# --- The envelope --------------------------------------------------------------------


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _first_detail(trace: ProofTrace, status: RuleStatus) -> str:
    return next((r.detail for r in trace.results if r.status is status), "")


def summarize(decision: Decision, trace: ProofTrace, package_id: str) -> str:
    """One paragraph for a person: the decision and the rules behind it."""
    match decision.status:
        case DecisionStatus.BLOCKED:
            parts = [
                f"{rule.value} ({RULE_TITLES[rule]}): "
                + next(r.detail for r in trace.entry(rule).results if r.status is RuleStatus.FAIL)
                for rule in decision.failing
            ]
            return (
                f"{package_id} is blocked by {_plural(len(parts), 'failing rule')}: "
                + "; ".join(parts)
            )
        case DecisionStatus.NEEDS_HUMAN if decision.hold is not None:
            return (
                f"Every rule passes for {package_id}, but the evidence confidence "
                f"{decision.hold.confidence:.2f} is below the policy floor "
                f"{decision.hold.floor:.2f}, so a person must confirm before release."
            )
        case DecisionStatus.NEEDS_HUMAN:
            rules = ", ".join(rule.value for rule in decision.unresolved)
            first = _first_detail(trace, RuleStatus.UNRESOLVED)
            return (
                f"{package_id} needs a person: "
                f"{_plural(len(decision.unresolved), 'rule')} unresolved ({rules}). {first}"
            ).strip()
        case DecisionStatus.READY_PARTIAL:
            scope = decision.released_scope
            assert scope is not None  # the Decision validator guarantees it
            sections = f" (sections {scope.sections})" if scope.sections else ""
            return (
                f"{package_id} may be released in part: only {scope.scope}{sections}, under "
                "the R9 early or partial release exception. Everything outside that scope "
                "stays on hold."
            )
        case DecisionStatus.READY:
            return (
                f"{package_id} is ready for release: every rule R1 to R10 passes with "
                "cited evidence."
            )


def _hold_finding(decision: Decision, confidence: Confidence) -> Finding | None:
    hold = decision.hold
    if hold is None:
        return None
    weakest = confidence.weakest
    shown = f" The weakest citation is {where(weakest)}." if weakest is not None else ""
    return Finding(
        rule=CONFIDENCE_RULE,
        status=RuleStatus.UNRESOLVED,
        code=HOLD_CODE,
        detail=f"Evidence confidence {hold.confidence:.2f} is below the policy floor "
        f"{hold.floor:.2f}, so the {hold.would_be.value} decision is held.{shown}",
        evidence=[hold.evidence, *([weakest] if weakest is not None else [])],
    )


def _input_hash(
    records: PackageRecords, policy: Policy, supplied: Mapping[ToolName, BaseModel] | None
) -> str:
    snapshot: dict[str, Any] = {"records": records, "policy": policy}
    if supplied:
        snapshot["outputs"] = {tool.value: output for tool, output in supplied.items()}
    return snapshot_hash(snapshot)


def check_release_readiness(
    records: PackageRecords,
    policy: Policy,
    *,
    outputs: Mapping[ToolName, BaseModel] | None = None,
    registry: RuleRegistry | None = None,
    run_id: str | None = None,
) -> Envelope:
    """Tool 6 for one package as of ``records.as_of``, under ``policy``.

    ``outputs`` supplies the answers of tools 2 to 5 when the caller already has them;
    otherwise they are computed from ``records``. ``registry`` replaces the default set
    of rules, for tests.
    """
    started = time.perf_counter()
    warnings: list[str] = []
    if outputs is None:
        computed, warnings = run_specialists(records, policy)
    else:
        computed = dict(outputs)
    ctx = RuleContext(records=records, policy=policy, outputs=computed)
    registry = registry if registry is not None else default_registry()
    trace = apply_partial_release(registry.evaluate(ctx))

    decision = decide(trace)
    confidence = assess_confidence(trace, decision, records, policy)
    decision = hold_for_confidence(decision, confidence.value, policy)
    if decision.hold is not None:
        confidence = confidence.held()

    package = records.package_id
    handoffs: list[Handoff] = build_handoffs(trace, decision, package_id=package)
    findings = trace.findings()
    held = _hold_finding(decision, confidence)
    if held is not None and decision.hold is not None:
        findings.append(held)
        handoffs.append(confidence_handoff(decision.hold, confidence.weakest, package_id=package))

    missing = [
        entry.rule.value
        for entry in trace.entries
        if any(r.code == f"{entry.rule.value}.{NOT_REGISTERED}" for r in entry.results)
    ]
    if missing:
        warnings.append(
            f"No check is registered for {', '.join(missing)}, so "
            f"{'it is' if len(missing) == 1 else 'they are'} unresolved and the package "
            "cannot be ready."
        )
    synthetic = records.synthetic_data or policy.synthetic
    envelope = Envelope(
        tool=ToolName.CHECK_RELEASE_READINESS,
        run_id=run_id or new_id(IdPrefix.RUN),
        as_of=records.as_of,
        project_id=records.project_id,
        package_id=package,
        synthetic_data=synthetic,
        status=decision.envelope_status,
        confidence=confidence.value,
        confidence_basis=list(confidence.basis),
        summary=summarize(decision, trace, package),
        findings=findings,
        handoff=handoffs[0] if handoffs else None,
        handoffs=handoffs,
        result={
            "decision": decision.model_dump(mode="json"),
            "proof_trace": trace.model_dump(mode="json")["entries"],
            "specialists": specialist_summaries(computed, policy, synthetic),
            "rules_registered": [rule.value for rule in registry.ids],
            "confidence_signals": confidence.signals.model_dump(mode="json"),
            "input_hash": _input_hash(records, policy, outputs),
            "policy_source": policy.source,
        },
        warnings=warnings,
    )
    elapsed = int((time.perf_counter() - started) * 1000)
    return envelope.model_copy(update={"timing_ms": elapsed})


__all__ = [
    "HOLD_CODE",
    "check_release_readiness",
    "default_registry",
    "rule_classes",
    "run_specialists",
    "specialist_summaries",
    "summarize",
]
