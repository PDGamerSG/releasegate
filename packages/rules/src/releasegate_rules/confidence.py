"""Confidence of a release decision, computed from its evidence (SPEC §6).

Confidence never comes from a model's opinion of itself (AGENTS.md, principle 6). It is
the product of evidence-quality factors, each between 0 and 1, rounded **down** to two
decimals so it is never overstated::

    confidence = reading * method * 0.9**ungrounded * 0.95**dropped
                 * 0.9**assumptions * completeness

* **reading** (grounding and extraction agreement): the lowest reading confidence of the
  record values the decision rests on. A record value's confidence is 1.0 for a native
  text layer, the OCR or vision confidence otherwise, lowered when two extraction paths
  disagree (:class:`~releasegate_core.records.Grounded`).
* **method** (rule determinism): whether the decisive values were read from a text layer
  or structured file (1.0), by OCR or a vision model (0.95), or by a text model without
  an independent extraction or by hand (0.9).
  A value whose method is not recorded counts as 0.95.
* **ungrounded**: decisive document citations that match no grounded value on file.
* **dropped**: values the grounding guard dropped (``records.issues``) on a cited document.
* **assumptions**: policy defaults cited as ``assumption`` because the documents are silent.
* **completeness**: the share of rules R1 to R10 that reached ``pass`` or ``fail``. A
  ``blocked`` decision rests on its failing rules alone, so completeness is not counted.

The decision rests on the failing results when it is ``blocked``, and on the passing
results otherwise. Every factor is monotonic: better evidence never lowers confidence.
The factors behind a value are reported as ``confidence_basis`` codes (:data:`BASIS_CODES`).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator
from typing import Annotated, Final, cast

from pydantic import BaseModel, ConfigDict, Field

from releasegate_core.enums import DecisionStatus, EvidenceKind, ExtractionMethod, RuleStatus
from releasegate_core.evidence import Evidence
from releasegate_core.policy import Policy
from releasegate_core.records import Grounded, PackageRecords
from releasegate_rules.decision import Decision
from releasegate_rules.registry import INVALID_RESULT, NO_RESULT, NOT_REGISTERED, RULE_ERROR
from releasegate_rules.result import RuleResult
from releasegate_rules.trace import ProofTrace

METHOD_FACTOR: Final[dict[ExtractionMethod, float]] = {
    ExtractionMethod.NATIVE_TEXT: 1.0,
    ExtractionMethod.SPREADSHEET: 1.0,
    ExtractionMethod.SCHEDULE: 1.0,
    ExtractionMethod.EMAIL: 1.0,
    ExtractionMethod.STRUCTURED_INPUT: 1.0,
    ExtractionMethod.OCR: 0.95,
    ExtractionMethod.VISION: 0.95,
    ExtractionMethod.MODEL_EXTRACTED: 0.9,
    ExtractionMethod.MANUAL: 0.9,
}
"""How deterministic a value is, by how it was read."""
UNKNOWN_METHOD_FACTOR: Final = 0.95
UNGROUNDED_FACTOR: Final = 0.9
DROPPED_FACTOR: Final = 0.95
ASSUMPTION_FACTOR: Final = 0.9

METHOD_CODES: Final[dict[ExtractionMethod, str]] = {
    ExtractionMethod.NATIVE_TEXT: "native_text_layer",
    ExtractionMethod.SPREADSHEET: "spreadsheet_cells",
    ExtractionMethod.SCHEDULE: "schedule_file",
    ExtractionMethod.EMAIL: "email_body",
    ExtractionMethod.STRUCTURED_INPUT: "structured_input",
    ExtractionMethod.OCR: "ocr_text",
    ExtractionMethod.VISION: "vision_read",
    ExtractionMethod.MODEL_EXTRACTED: "model_extracted",
    ExtractionMethod.MANUAL: "hand_entered",
}

BASIS_CODES: Final[dict[str, str]] = {
    "grounded_all_fields": "Every decisive document citation is a grounded value on file, "
    "and no value was dropped from a cited document.",
    "ungrounded_citations": "A decisive citation matches no grounded value on file.",
    "dropped_values": "The grounding guard dropped values from a cited document.",
    "no_document_evidence": "The decision cites no document.",
    **{code: f"Decisive values were read as {m.value}." for m, code in METHOD_CODES.items()},
    "extraction_method_unknown": "How a decisive value was read is not recorded.",
    "below_ocr_threshold": "A decisive value was read below the policy's OCR threshold.",
    "policy_settings": "The decision cites the project policy.",
    "policy_assumption": "The decision rests on a policy default labeled as an assumption.",
    "caller_input": "The decision cites a value supplied by the caller.",
    "deterministic_rules": "Every rule ran as deterministic code.",
    "rule_error": "A rule could not be evaluated, so it is unresolved.",
    "decisive_failures": "Blocked: confidence rests on the failing rules alone.",
    "all_rules_decided": "Every rule R1 to R10 reached pass or fail.",
    "incomplete_rules": "At least one rule is unresolved.",
    "rules_not_registered": "At least one rule has no registered check.",
    "below_decision_floor": "Confidence is below the policy floor, so a person must confirm.",
}
"""Every ``confidence_basis`` code this module emits, with its meaning."""

_FRAMEWORK_ERRORS: Final = frozenset({RULE_ERROR, NO_RESULT, INVALID_RESULT})


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


Unit = Annotated[float, Field(ge=0.0, le=1.0)]
Count = Annotated[int, Field(ge=0)]


class Signals(_Frozen):
    """The evidence-quality signals behind one confidence value."""

    reading: Unit = 1.0
    """Lowest reading confidence of a decisive, grounded value."""
    methods: frozenset[ExtractionMethod] = frozenset()
    unknown_methods: Count = 0
    document_citations: Count = 0
    ungrounded: Count = 0
    dropped: Count = 0
    assumptions: Count = 0
    policy_citations: Count = 0
    input_citations: Count = 0
    decided: Count = 10
    """Rules that reached ``pass`` or ``fail``."""
    total: Annotated[int, Field(ge=1)] = 10
    count_completeness: bool = True
    rule_errors: Count = 0
    not_registered: Count = 0
    below_ocr_threshold: bool = False

    @property
    def method(self) -> float:
        factors = [METHOD_FACTOR[m] for m in self.methods]
        if self.unknown_methods:
            factors.append(UNKNOWN_METHOD_FACTOR)
        return min(factors, default=1.0)

    @property
    def completeness(self) -> float:
        if not self.count_completeness:
            return 1.0
        return min(self.decided, self.total) / self.total


class Confidence(_Frozen):
    """A confidence value, the codes that explain it and the signals it came from."""

    value: Unit
    basis: tuple[str, ...]
    signals: Signals
    weakest: Evidence | None = None
    """The decisive document citation of lowest quality, for a hand-off to check."""

    def held(self) -> Confidence:
        """The same confidence, marked as below the policy's decision floor."""
        if "below_decision_floor" in self.basis:
            return self
        return self.model_copy(update={"basis": (*self.basis, "below_decision_floor")})


def score(signals: Signals) -> float:
    """Combine the signals into one value in [0, 1], rounded down to two decimals."""
    raw = (
        signals.reading
        * signals.method
        * UNGROUNDED_FACTOR**signals.ungrounded
        * DROPPED_FACTOR**signals.dropped
        * ASSUMPTION_FACTOR**signals.assumptions
        * signals.completeness
    )
    return max(0.0, min(1.0, math.floor(raw * 100 + 1e-9) / 100))


def basis_codes(signals: Signals) -> tuple[str, ...]:
    """The ``confidence_basis`` codes for ``signals``, in a fixed order."""
    codes: list[str] = []
    if signals.document_citations == 0:
        codes.append("no_document_evidence")
    elif signals.ungrounded == 0 and signals.dropped == 0:
        codes.append("grounded_all_fields")
    if signals.ungrounded:
        codes.append("ungrounded_citations")
    if signals.dropped:
        codes.append("dropped_values")
    codes += [code for method, code in METHOD_CODES.items() if method in signals.methods]
    if signals.unknown_methods:
        codes.append("extraction_method_unknown")
    if signals.below_ocr_threshold:
        codes.append("below_ocr_threshold")
    if signals.policy_citations:
        codes.append("policy_settings")
    if signals.assumptions:
        codes.append("policy_assumption")
    if signals.input_citations:
        codes.append("caller_input")
    codes.append("rule_error" if signals.rule_errors else "deterministic_rules")
    if not signals.count_completeness:
        codes.append("decisive_failures")
    codes.append("all_rules_decided" if signals.decided >= signals.total else "incomplete_rules")
    if signals.not_registered:
        codes.append("rules_not_registered")
    return tuple(codes)


# --- Reading the records -------------------------------------------------------------


class _Reading:
    __slots__ = ("confidence", "method")

    def __init__(self, confidence: float, method: ExtractionMethod | None) -> None:
        self.confidence = confidence
        self.method = method


def _children(node: object) -> Iterator[object]:
    if isinstance(node, BaseModel):
        for name in type(node).model_fields:
            yield getattr(node, name)
    elif isinstance(node, list | tuple | set | frozenset):
        yield from cast("Iterable[object]", node)
    elif isinstance(node, dict):
        yield from cast("dict[object, object]", node).values()


def _record(
    index: dict[Evidence, _Reading],
    evidence: Evidence,
    confidence: float,
    method: ExtractionMethod | None,
) -> None:
    method = evidence.method or method
    known = index.get(evidence)
    if known is None:
        index[evidence] = _Reading(confidence, method)
        return
    known.confidence = min(known.confidence, confidence)
    if known.method is None or (
        method is not None and METHOD_FACTOR[method] < METHOD_FACTOR[known.method]
    ):
        known.method = method or known.method


def _walk(node: object, method: ExtractionMethod | None, index: dict[Evidence, _Reading]) -> None:
    if isinstance(node, Grounded):
        grounded = cast("Grounded[object]", node)
        _record(index, grounded.evidence, grounded.confidence, method)
        return
    if isinstance(node, Evidence):
        _record(index, node, 1.0, method)
        return
    if isinstance(node, BaseModel):
        own = getattr(node, "method", None)
        if isinstance(own, ExtractionMethod):
            method = own
    for child in _children(node):
        _walk(child, method, index)


def reading_index(records: PackageRecords) -> dict[Evidence, tuple[float, ExtractionMethod | None]]:
    """Every citation in ``records``, with the lowest confidence of a value it grounds and
    the method that read it (the citation's own, else its stamp's, else its document's)."""
    index: dict[Evidence, _Reading] = {}
    documents = {d.doc_id: d.method for d in records.documents}
    for name in type(records).model_fields:
        if name != "documents":
            _walk(getattr(records, name), None, index)
    return {
        evidence: (
            reading.confidence,
            reading.method or (documents.get(evidence.doc_id) if evidence.doc_id else None),
        )
        for evidence, reading in index.items()
    }


# --- Assessing a decision ------------------------------------------------------------


def _decisive(trace: ProofTrace, decision: Decision) -> list[RuleResult]:
    wanted = RuleStatus.FAIL if decision.status is DecisionStatus.BLOCKED else RuleStatus.PASS
    return [r for r in trace.results if r.status is wanted]


def _framework_count(trace: ProofTrace, names: frozenset[str]) -> int:
    return sum(
        1 for entry in trace.entries if any(r.code.split(".", 1)[1] in names for r in entry.results)
    )


def assess_confidence(
    trace: ProofTrace, decision: Decision, records: PackageRecords, policy: Policy
) -> Confidence:
    """The confidence of ``decision``, built from the evidence it rests on."""
    index = reading_index(records)
    decisive = _decisive(trace, decision)
    cited = list(dict.fromkeys(evidence for result in decisive for evidence in result.evidence))
    documents = [e for e in cited if e.kind is EvidenceKind.DOCUMENT]
    readings: list[float] = []
    methods: set[ExtractionMethod] = set()
    unknown = 0
    ungrounded = 0
    weakest: tuple[float, Evidence] | None = None
    for evidence in documents:
        found = index.get(evidence)
        if found is None:
            # Counted once, as ungrounded; its method is unknowable unless it says.
            ungrounded += 1
            quality, method = UNGROUNDED_FACTOR, evidence.method
            if method is not None:
                methods.add(method)
                quality *= METHOD_FACTOR[method]
        else:
            confidence, method = found
            readings.append(confidence)
            if method is None:
                unknown += 1
                quality = confidence * UNKNOWN_METHOD_FACTOR
            else:
                methods.add(method)
                quality = confidence * METHOD_FACTOR[method]
        if weakest is None or quality < weakest[0]:
            weakest = (quality, evidence)
    cited_docs = {e.doc_id for e in documents}
    reading = min(readings, default=1.0)
    decided = len(trace.rules_with(RuleStatus.PASS)) + len(trace.rules_with(RuleStatus.FAIL))
    signals = Signals(
        reading=reading,
        methods=frozenset(methods),
        unknown_methods=unknown,
        document_citations=len(documents),
        ungrounded=ungrounded,
        dropped=sum(1 for issue in records.issues if issue.doc_id in cited_docs),
        assumptions=sum(1 for e in cited if e.kind is EvidenceKind.ASSUMPTION),
        policy_citations=sum(1 for e in cited if e.kind is EvidenceKind.POLICY),
        input_citations=sum(1 for e in cited if e.kind is EvidenceKind.INPUT),
        decided=decided,
        total=len(trace.entries),
        count_completeness=decision.status is not DecisionStatus.BLOCKED,
        rule_errors=_framework_count(trace, _FRAMEWORK_ERRORS),
        not_registered=_framework_count(trace, frozenset({NOT_REGISTERED})),
        below_ocr_threshold=bool(readings) and reading < policy.confidence.min_ocr_confidence,
    )
    return Confidence(
        value=score(signals),
        basis=basis_codes(signals),
        signals=signals,
        weakest=weakest[1] if weakest is not None else None,
    )


__all__ = [
    "ASSUMPTION_FACTOR",
    "BASIS_CODES",
    "DROPPED_FACTOR",
    "METHOD_CODES",
    "METHOD_FACTOR",
    "UNGROUNDED_FACTOR",
    "UNKNOWN_METHOD_FACTOR",
    "Confidence",
    "Signals",
    "assess_confidence",
    "basis_codes",
    "reading_index",
    "score",
]
