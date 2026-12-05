"""Confidence from evidence: grounding, reading method, completeness. Never self-rated."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from releasegate_core.enums import (
    Disposition,
    DocType,
    EvidenceKind,
    ExtractionMethod,
    RuleId,
    RuleStatus,
)
from releasegate_core.evidence import Evidence
from releasegate_core.records import (
    ExtractionIssue,
    Grounded,
    PackageRecords,
    PoRevision,
    SourceDocument,
    Stamp,
)
from releasegate_rules.confidence import (
    BASIS_CODES,
    METHOD_FACTOR,
    Confidence,
    Signals,
    assess_confidence,
    basis_codes,
    reading_index,
    score,
)
from releasegate_rules.decision import decide
from releasegate_rules.registry import RuleRegistry
from releasegate_rules.result import RuleResult
from releasegate_rules.trace import ProofTrace

from .conftest import cite, make_context, make_policy, make_records
from .test_registry import Behaviour, Scripted
from .traces import result, trace_of

PO_DOC = "po-alpha-1001-r3"
STAMP_DOC = "stamp-swgr-a-b"


def grounded(quote: str, doc: str = PO_DOC, confidence: float = 1.0) -> Grounded[str]:
    return Grounded[str](value=quote, evidence=cite(quote, doc_id=doc), confidence=confidence)


def source(doc: str, method: ExtractionMethod) -> SourceDocument:
    sha = hashlib.sha256(doc.encode()).hexdigest()
    return SourceDocument(doc_id=doc, sha256=sha, doc_type=DocType.PURCHASE_ORDER, method=method)


def po_with(*values: Grounded[str]) -> PoRevision:
    return PoRevision(
        doc_id=PO_DOC,
        po_number=grounded("PO-ALPHA-1001"),
        revision=grounded("Revision 3"),
        attributes={f"a{i}": value for i, value in enumerate(values)},
    )


def records_with(
    *values: Grounded[str],
    method: ExtractionMethod | None = ExtractionMethod.NATIVE_TEXT,
    stamps: Sequence[Stamp] = (),
    issues: Sequence[ExtractionIssue] = (),
) -> PackageRecords:
    documents = [source(PO_DOC, method)] if method is not None else []
    return make_records(
        documents=documents, po_revisions=[po_with(*values)], stamps=stamps, issues=issues
    )


def citing(
    evidence: Sequence[Evidence], statuses: dict[RuleId, RuleStatus] | None = None
) -> ProofTrace:
    """A trace whose every pass and fail cites ``evidence``."""
    chosen = statuses or {}
    extra: dict[RuleId, list[RuleResult]] = {
        rule: [result(rule, chosen.get(rule, RuleStatus.PASS), evidence=evidence)]
        for rule in RuleId
        if chosen.get(rule, RuleStatus.PASS) is not RuleStatus.UNRESOLVED
    }
    return trace_of(chosen, extra=extra)


def assess(trace: ProofTrace, records: PackageRecords, **policy: object) -> Confidence:
    return assess_confidence(trace, decide(trace), records, make_policy(**policy))


# --- Score and basis -----------------------------------------------------------------


def test_signals_with_nothing_against_them_score_one() -> None:
    assert score(Signals()) == 1.0
    assert basis_codes(Signals()) == (
        "no_document_evidence",
        "deterministic_rules",
        "all_rules_decided",
    )


def test_score_rounds_down_never_up() -> None:
    # 0.9 * 0.95 = 0.855, shown as 0.85
    assert score(Signals(reading=0.9, methods=frozenset({ExtractionMethod.OCR}))) == 0.85
    assert score(Signals(decided=7)) == 0.7


def test_every_basis_code_is_documented() -> None:
    worst = Signals(
        reading=0.5,
        methods=frozenset(ExtractionMethod),
        unknown_methods=1,
        document_citations=3,
        ungrounded=1,
        dropped=1,
        assumptions=1,
        policy_citations=1,
        input_citations=1,
        decided=4,
        count_completeness=False,
        rule_errors=1,
        not_registered=1,
        below_ocr_threshold=True,
    )
    emitted = {
        *basis_codes(worst),
        *basis_codes(Signals(document_citations=1)),
        *basis_codes(Signals()),
    }
    emitted.add("below_decision_floor")
    assert emitted == set(BASIS_CODES)


qualities = st.builds(
    Signals,
    reading=st.floats(0.0, 1.0),
    methods=st.frozensets(st.sampled_from(ExtractionMethod)),
    unknown_methods=st.integers(0, 3),
    ungrounded=st.integers(0, 5),
    dropped=st.integers(0, 5),
    assumptions=st.integers(0, 5),
    decided=st.integers(0, 10),
    count_completeness=st.booleans(),
)


@settings(max_examples=2_000, deadline=None)
@given(qualities, st.data())
def test_better_evidence_never_lowers_confidence(base: Signals, data: st.DataObject) -> None:
    better = Signals(
        reading=data.draw(st.floats(base.reading, 1.0)),
        methods=frozenset(
            m for m in base.methods if data.draw(st.booleans()) or METHOD_FACTOR[m] == 1.0
        ),
        unknown_methods=data.draw(st.integers(0, base.unknown_methods)),
        ungrounded=data.draw(st.integers(0, base.ungrounded)),
        dropped=data.draw(st.integers(0, base.dropped)),
        assumptions=data.draw(st.integers(0, base.assumptions)),
        decided=data.draw(st.integers(base.decided, 10)),
        count_completeness=base.count_completeness,
    )
    assert score(better) >= score(base)
    assert 0.0 <= score(base) <= 1.0


# --- Reading the records -------------------------------------------------------------


def test_reading_index_takes_the_stamp_method_over_the_document_method() -> None:
    read = Grounded[Disposition](
        value=Disposition.APPROVED,
        evidence=cite("APPROVED", doc_id=STAMP_DOC),
        confidence=0.91,
    )
    stamp = Stamp(doc_id=STAMP_DOC, disposition=read, method=ExtractionMethod.VISION)
    index = reading_index(records_with(grounded("4000 A"), stamps=[stamp]))
    assert index[read.evidence] == (0.91, ExtractionMethod.VISION)
    assert index[cite("4000 A")] == (1.0, ExtractionMethod.NATIVE_TEXT)


def test_one_citation_grounding_two_values_keeps_the_lower_confidence() -> None:
    shared = cite("3200 A")
    low = Grounded[str](value="3200 A", evidence=shared, confidence=0.7)
    high = Grounded[str](value="3200", evidence=shared, confidence=0.99)
    assert reading_index(records_with(high, low))[shared][0] == 0.7


# --- Assessing decisions -------------------------------------------------------------


def test_ready_on_native_grounded_values_is_fully_confident() -> None:
    value = grounded("4000 A")
    confidence = assess(citing([value.evidence]), records_with(value))
    assert confidence.value == 1.0
    assert confidence.basis == (
        "grounded_all_fields",
        "native_text_layer",
        "deterministic_rules",
        "all_rules_decided",
    )


def test_ocr_values_lower_confidence_and_are_named_weakest() -> None:
    sharp = grounded("480Y/277V")
    blurred = grounded("65 kAIC", confidence=0.9)
    records = records_with(sharp, blurred, method=ExtractionMethod.OCR)
    confidence = assess(citing([sharp.evidence, blurred.evidence]), records)
    assert confidence.value == 0.85
    assert "ocr_text" in confidence.basis
    assert "below_ocr_threshold" not in confidence.basis
    assert confidence.weakest == blurred.evidence


def test_a_value_read_below_the_ocr_threshold_is_flagged() -> None:
    blurred = grounded("65 kAIC", confidence=0.5)
    confidence = assess(citing([blurred.evidence]), records_with(blurred))
    assert "below_ocr_threshold" in confidence.basis
    assert confidence.value == 0.5


def test_hand_entered_values_count_as_less_deterministic() -> None:
    value = grounded("4000 A")
    confidence = assess(citing([value.evidence]), records_with(value, method=None))
    assert "extraction_method_unknown" in confidence.basis
    manual = assess(citing([value.evidence]), records_with(value, method=ExtractionMethod.MANUAL))
    assert (confidence.value, manual.value) == (0.95, 0.9)
    assert "hand_entered" in manual.basis


def test_a_citation_matching_no_record_value_is_ungrounded() -> None:
    value = grounded("4000 A")
    stray = cite("not on file", doc_id="po-alpha-1001-r9")
    confidence = assess(citing([value.evidence, stray]), records_with(value))
    assert "ungrounded_citations" in confidence.basis
    assert "grounded_all_fields" not in confidence.basis
    assert confidence.value == 0.9
    assert confidence.weakest == stray


def test_values_dropped_from_a_cited_document_lower_confidence() -> None:
    value = grounded("4000 A")
    issues = [
        ExtractionIssue(doc_id=PO_DOC, field="interrupting_rating", reason="not_grounded"),
        ExtractionIssue(doc_id="unrelated-doc", field="x", reason="unreadable"),
    ]
    confidence = assess(citing([value.evidence]), records_with(value, issues=issues))
    assert confidence.signals.dropped == 1
    assert "dropped_values" in confidence.basis
    assert confidence.value == 0.95


def test_policy_citations_are_reported_and_assumptions_cost_confidence() -> None:
    policy = make_policy()
    setting = policy.cite("approvals.for_record_only_permits_release", "false")
    default = policy.cite("window.default_transit_days", "12", assumption=True)
    value = grounded("4000 A")
    confidence = assess(citing([value.evidence, setting, default]), records_with(value))
    assert {"policy_settings", "policy_assumption"} <= set(confidence.basis)
    assert confidence.value == 0.9
    assert default.kind is EvidenceKind.ASSUMPTION


def test_unresolved_rules_lower_confidence_through_completeness() -> None:
    value = grounded("4000 A")
    trace = citing(
        [value.evidence], {RuleId.R4: RuleStatus.UNRESOLVED, RuleId.R7: RuleStatus.UNRESOLVED}
    )
    confidence = assess(trace, records_with(value))
    assert confidence.value == 0.8
    assert "incomplete_rules" in confidence.basis


def test_blocked_rests_on_the_failing_evidence_alone() -> None:
    clear = grounded("4000 A")
    blurred = grounded("3200 A", confidence=0.4)
    statuses = {RuleId.R5: RuleStatus.FAIL, RuleId.R7: RuleStatus.UNRESOLVED}
    extra = {
        rule: [result(rule, RuleStatus.PASS, evidence=[blurred.evidence])]
        for rule in RuleId
        if rule not in statuses
    }
    extra[RuleId.R5] = [result(RuleId.R5, RuleStatus.FAIL, evidence=[clear.evidence])]
    trace = trace_of(statuses, extra=extra)
    confidence = assess(trace, records_with(clear, blurred))
    assert confidence.value == 1.0
    assert {"decisive_failures", "incomplete_rules"} <= set(confidence.basis)


def test_rules_that_were_not_registered_or_crashed_are_reported() -> None:
    registry = RuleRegistry(
        [Scripted(RuleId.R1, Behaviour.PASS), Scripted(RuleId.R2, Behaviour.RAISE)]
    )
    ctx = make_context()
    trace = registry.evaluate(ctx)
    confidence = assess_confidence(trace, decide(trace), ctx.records, ctx.policy)
    assert confidence.signals.not_registered == 8
    assert confidence.signals.rule_errors == 1
    assert {"rule_error", "rules_not_registered", "incomplete_rules"} <= set(confidence.basis)
    assert "deterministic_rules" not in confidence.basis
    # One rule decided out of ten, on a citation that matches no record value: 0.1 * 0.9.
    assert confidence.value == 0.09


@settings(max_examples=200, deadline=None)
@given(st.floats(0.0, 1.0), st.floats(0.0, 1.0))
def test_a_better_reading_of_a_cited_value_never_lowers_confidence(a: float, b: float) -> None:
    low, high = sorted((a, b))
    scores: list[float] = []
    for reading in (low, high):
        value = grounded("4000 A", confidence=reading)
        scores.append(assess(citing([value.evidence]), records_with(value)).value)
    assert scores[0] <= scores[1]


@pytest.mark.parametrize("held", [1, 2])
def test_held_adds_the_floor_code_once(held: int) -> None:
    value = grounded("4000 A")
    confidence = assess(citing([value.evidence]), records_with(value))
    for _ in range(held):
        confidence = confidence.held()
    assert confidence.basis.count("below_decision_floor") == 1
