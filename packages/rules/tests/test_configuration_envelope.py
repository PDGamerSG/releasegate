"""configuration_envelope: tool 3's envelope, cited on both sides. Synthetic."""

from __future__ import annotations

from datetime import date

from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus
from releasegate_core.envelope import Envelope
from releasegate_core.ids import IdPrefix, new_id
from releasegate_rules.configuration import ConfigurationMatch, configuration_envelope

from .configuration_records import BASE, po, run, stamp, sub, swgr_a_chain, with_


def envelope(result: ConfigurationMatch) -> Envelope:
    return configuration_envelope(result, run_id=new_id(IdPrefix.RUN), synthetic_data=True)


def test_attribute_missing_from_the_submittal_goes_to_the_document_controller() -> None:
    result = run(
        [po("0", date(2026, 5, 4), BASE)],
        [sub("B", date(2026, 7, 27), with_(BASE, main_bus_ampacity=None))],
    )
    result_envelope = envelope(result)
    assert result_envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert result_envelope.handoff is not None
    assert result_envelope.handoff.role is Role.DOCUMENT_CONTROLLER
    finding = next(
        f for f in result_envelope.findings if f.rule == "configuration.main_bus_ampacity"
    )
    assert finding.status is RuleStatus.UNRESOLVED
    assert [e.doc_id for e in finding.evidence] == ["po-alpha-1001-r0"]


def test_attribute_missing_from_the_po_goes_to_the_buyer() -> None:
    result = run([po("0", date(2026, 5, 4), with_(BASE, main_bus_ampacity=None))])
    handoff = envelope(result).handoff
    assert handoff is not None
    assert handoff.role is Role.BUYER


def test_mismatch_envelope_cites_both_documents_and_hands_off_to_the_engineer() -> None:
    result_envelope = envelope(run(swgr_a_chain()))
    assert result_envelope.status is EnvelopeStatus.OK
    finding = next(
        f for f in result_envelope.findings if f.rule == "configuration.main_bus_ampacity"
    )
    assert finding.status is RuleStatus.FAIL
    assert [e.doc_id for e in finding.evidence] == ["po-alpha-1001-r3", "sub-swgr-a-b"]
    assert [e.quote for e in finding.evidence] == ["4000 A", "3200 A"]
    assert finding.detail == (
        "Main bus ampacity mismatch: PO Rev 3 = 4000 A; approved submittal Rev B = 3200 A"
    )
    assert result_envelope.handoff is not None
    assert result_envelope.handoff.role is Role.ENGINEER_OF_RECORD
    assert result_envelope.handoff.reason.startswith("Configuration changed after approval")
    assert "PO Rev 3" in result_envelope.handoff.evidence_needed
    assert "2026-08-14" in result_envelope.summary


def test_matching_envelope_is_ok_with_confidence_from_grounding() -> None:
    result_envelope = envelope(run([po("0", date(2026, 5, 4), BASE)]))
    assert result_envelope.status is EnvelopeStatus.OK
    assert result_envelope.confidence == 1.0
    assert "grounding_floor" in result_envelope.confidence_basis
    passes = [f for f in result_envelope.findings if f.status is RuleStatus.PASS]
    assert passes
    assert all(len(f.evidence) == 2 for f in passes)
    assert result_envelope.result["comparisons"]


def test_attribute_neither_side_states_has_no_finding() -> None:
    result_envelope = envelope(run([po("0", date(2026, 5, 4), BASE)]))
    assert not any(f.rule == "configuration.finish" for f in result_envelope.findings)


def test_nothing_comparable_needs_a_person() -> None:
    result = run(
        [po("0", date(2026, 5, 4), {"ship_to": "Gate 3"})],
        [sub("B", date(2026, 7, 27), {"documentation": "Three sets"})],
    )
    result_envelope = envelope(result)
    assert result_envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert result_envelope.findings[-1].code == "configuration.not_compared"
    assert result_envelope.handoff is not None
    assert result_envelope.handoff.role is Role.DOCUMENT_CONTROLLER


def test_without_an_approved_submittal_the_envelope_abstains() -> None:
    result_envelope = envelope(run([po("0", date(2026, 5, 4), BASE)], stamps=[]))
    assert result_envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert result_envelope.confidence == 0.0
    assert result_envelope.confidence_basis == ["abstained"]
    assert result_envelope.findings[-1].code == "configuration.not_compared"


def test_non_critical_change_is_a_cited_passing_finding() -> None:
    result = run(
        [
            po("0", date(2026, 5, 4), BASE),
            po("1", date(2026, 9, 1), with_(BASE, ship_to="UPS room 2.06, level 2")),
        ]
    )
    result_envelope = envelope(result)
    assert result_envelope.status is EnvelopeStatus.OK
    finding = next(f for f in result_envelope.findings if f.rule == "configuration.change.ship_to")
    assert finding.status is RuleStatus.PASS
    assert "noted only" in finding.detail
    assert [e.doc_id for e in finding.evidence] == ["po-alpha-1001-r0", "po-alpha-1001-r1"]


def test_blocking_change_is_a_failing_finding() -> None:
    result_envelope = envelope(run(swgr_a_chain()))
    finding = next(
        f for f in result_envelope.findings if f.rule == "configuration.change.main_bus_ampacity"
    )
    assert finding.status is RuleStatus.FAIL
    assert [e.quote for e in finding.evidence] == ["3200 A", "4000 A"]


def test_text_needing_review_goes_to_the_engineer_with_the_question() -> None:
    result = run(
        [po("0", date(2026, 5, 4), BASE)],
        [sub("B", date(2026, 7, 27), with_(BASE, section_layout="Main and three feeders"))],
    )
    result_envelope = envelope(result)
    assert result_envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert result_envelope.handoff is not None
    assert result_envelope.handoff.role is Role.ENGINEER_OF_RECORD
    assert result_envelope.handoff.question is not None
    assert "Main and three feeders" in result_envelope.handoff.question


def test_low_extraction_confidence_lowers_the_envelope_confidence() -> None:
    revision = po("0", date(2026, 5, 4), BASE)
    shaky = revision.attributes["main_bus_ampacity"].model_copy(update={"confidence": 0.6})
    revision = revision.model_copy(
        update={"attributes": {**revision.attributes, "main_bus_ampacity": shaky}}
    )
    result_envelope = envelope(run([revision], stamps=[stamp("B", date(2026, 8, 14))]))
    assert result_envelope.status is EnvelopeStatus.OK
    assert result_envelope.confidence == 0.6
