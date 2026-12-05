"""release_evidence_packet indexes a supplied verdict and never changes or reruns it."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import pytest

from releasegate_actions.release_evidence import (
    PacketInputError,
    printable_packet,
    release_evidence_packet,
)
from releasegate_core.enums import EnvelopeStatus, EvidenceKind, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.release_evidence import ReleaseEvidenceRequest
from releasegate_core.snapshot import snapshot_hash

from .conftest import configuration_mismatch, envelope, open_note, ready_verdict

POLICY = Evidence(
    kind=EvidenceKind.POLICY,
    source="policies/alpha.yaml#approvals",
    quote="for_record_only_permits_release: false",
)


def _later(verdict: Envelope, *, hours: int = 24) -> Envelope:
    return verdict.model_copy(
        update={"run_id": new_id(IdPrefix.RUN), "as_of": verdict.as_of + timedelta(hours=hours)}
    )


def test_packet_keeps_the_verdict_and_its_digest(no_network: None) -> None:
    verdict = ready_verdict()
    packet = release_evidence_packet(ReleaseEvidenceRequest(verdict=verdict))
    assert packet.verdict == verdict
    assert packet.verdict_sha256 == snapshot_hash(verdict)
    assert packet.superseded_by is None
    assert packet.controlling_records is None
    (document,) = packet.documents
    assert document.doc_id == "rel-swgr-a"
    assert [r.field for r in document.references] == [f.rule for f in verdict.findings]
    assert {r.run_id for r in document.references} == {verdict.run_id}


def test_policy_citations_stay_in_the_findings_but_out_of_the_document_index() -> None:
    base = ready_verdict()
    findings = [
        f
        if f.rule != "R3"
        else Finding(
            rule="R3", status=RuleStatus.PASS, detail="Approved as noted.", evidence=[POLICY]
        )
        for f in base.findings
    ]
    verdict = envelope(ToolName.CHECK_RELEASE_READINESS, EnvelopeStatus.READY, findings)
    packet = release_evidence_packet(ReleaseEvidenceRequest(verdict=verdict))
    (document,) = packet.documents
    assert "R3" not in {r.field for r in document.references}
    printable = printable_packet(packet)
    assert "policy · policies/alpha.yaml#approvals" in printable
    assert "No hand-offs recorded." in printable


@pytest.mark.parametrize("source", [configuration_mismatch, open_note])
def test_only_a_readiness_verdict_can_be_exported(source: Callable[[], Envelope]) -> None:
    with pytest.raises(PacketInputError, match="readiness verdict"):
        release_evidence_packet(ReleaseEvidenceRequest(verdict=source()))


def test_a_later_verdict_marks_the_packet_superseded() -> None:
    verdict = ready_verdict()
    newer = _later(verdict)
    packet = release_evidence_packet(ReleaseEvidenceRequest(verdict=verdict, newer_verdict=newer))
    assert packet.superseded_by is not None
    assert packet.superseded_by.run_id == newer.run_id
    printable = printable_packet(packet)
    assert f"Superseded by supplied run {newer.run_id}" in printable
    assert "Freshness unverified" not in printable


@pytest.mark.parametrize(
    "change",
    [
        {"hours": -1},
        {"hours": 0},
        {"package": "SWGR-B"},
        {"same_run": True},
    ],
)
def test_a_newer_verdict_must_be_a_later_run_of_the_same_package(change: dict[str, object]) -> None:
    verdict = ready_verdict()
    newer = _later(verdict, hours=int(change.get("hours", 24)))  # type: ignore[arg-type]
    if "package" in change:
        newer = newer.model_copy(update={"package_id": change["package"]})
    if change.get("same_run"):
        newer = newer.model_copy(update={"run_id": verdict.run_id})
    with pytest.raises(PacketInputError, match="later run for the same package"):
        release_evidence_packet(ReleaseEvidenceRequest(verdict=verdict, newer_verdict=newer))


def test_controlling_records_from_another_tool_are_refused() -> None:
    verdict = ready_verdict()
    with pytest.raises(PacketInputError, match="package and as_of time"):
        release_evidence_packet(
            ReleaseEvidenceRequest(verdict=verdict, controlling_records=configuration_mismatch())
        )


def test_the_printable_view_names_a_partial_release_and_marks_synthetic_data() -> None:
    packet = release_evidence_packet(ReleaseEvidenceRequest(verdict=ready_verdict(partial=True)))
    printable = printable_packet(packet)
    assert "<strong>Ready partial</strong>" in printable
    assert "<strong>Synthetic data</strong>" in printable
    assert "Release limited to sections 1-2" in printable
    assert packet.verdict_sha256 in printable
