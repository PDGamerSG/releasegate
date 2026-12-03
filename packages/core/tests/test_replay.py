"""Replay checks with a small deterministic decision function standing in for the rules."""

import hashlib
from datetime import UTC, datetime
from typing import Any

from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.replay import replay
from releasegate_core.snapshot import snapshot_hash

SHA = hashlib.sha256(b"synthetic").hexdigest()


def decide(snapshot: dict[str, Any]) -> Envelope:
    """Blocked when the PO frame differs from the submittal frame, else ok."""
    po, sub = snapshot["po_frame"], snapshot["submittal_frame"]
    evidence = [Evidence(doc_id="doc_po", sha256=SHA, page=2, quote=f"Main breaker {po}")]
    differs = po != sub
    return Envelope(
        tool=ToolName.MATCH_CONFIGURATION,
        run_id=new_id(IdPrefix.RUN),
        as_of=datetime(2026, 12, 4, tzinfo=UTC),
        synthetic_data=True,
        status=EnvelopeStatus.BLOCKED if differs else EnvelopeStatus.OK,
        confidence=0.9,
        summary="Frames differ" if differs else "Frames match",
        findings=[
            Finding(
                rule="R5",
                status=RuleStatus.FAIL if differs else RuleStatus.PASS,
                detail=f"PO {po}; submittal {sub}",
                evidence=evidence,
            )
        ],
        handoff=Handoff(role=Role.ENGINEER_OF_RECORD, reason="x", evidence_needed="y")
        if differs
        else None,
        timing_ms=7,
    )


SNAPSHOT = {"po_frame": "4000AF", "submittal_frame": "3200AF"}


def stored() -> dict[str, Any]:
    return decide(SNAPSHOT).model_dump(mode="json", by_alias=True)


def test_replay_of_same_snapshot_is_identical_despite_new_run_id() -> None:
    result = replay(SNAPSHOT, snapshot_hash(SNAPSHOT), stored(), decide)
    assert result.identical
    assert result.snapshot_intact
    assert result.differences == []


def test_replay_detects_a_tampered_snapshot() -> None:
    tampered = {**SNAPSHOT, "submittal_frame": "4000AF"}
    result = replay(tampered, snapshot_hash(SNAPSHOT), stored(), decide)
    assert not result.snapshot_intact
    assert not result.identical
    assert result.differences[0].startswith("input snapshot no longer matches")


def test_replay_detects_a_changed_decision() -> None:
    edited = stored()
    edited["status"] = "ok"
    result = replay(SNAPSHOT, snapshot_hash(SNAPSHOT), edited, decide)
    assert not result.identical
    assert any(d.startswith("status:") for d in result.differences)
