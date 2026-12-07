"""Builders for draft_actions tests: synthetic envelopes from specialists 3 to 6.

The values are those of synthetic project Alpha's switchgear package SWGR-A. No real
supplier, person or document is named.
"""

from __future__ import annotations

import hashlib
import socket
from datetime import UTC, datetime
from typing import Any

import pytest

from releasegate_core.drafts import DraftRequest
from releasegate_core.enums import (
    ClockBasis,
    EnvelopeStatus,
    Role,
    RuleId,
    RuleStatus,
    ToolName,
    WeekType,
)
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.release_window import (
    BindingEvent,
    InputSource,
    ReleaseWindowResult,
    TransitSource,
    WindowInput,
)

AS_OF = datetime(2026, 12, 4, 4, 30, tzinfo=UTC)


def cite(quote: str, doc_id: str, page: int = 1) -> Evidence:
    sha = hashlib.sha256(doc_id.encode()).hexdigest()
    return Evidence(doc_id=doc_id, sha256=sha, page=page, quote=quote)


def envelope(
    tool: ToolName,
    status: EnvelopeStatus,
    findings: list[Finding] | None = None,
    handoffs: list[Handoff] | None = None,
    *,
    package: str = "SWGR-A",
    confidence: float = 1.0,
) -> Envelope:
    handoffs = handoffs or []
    return Envelope(
        tool=tool,
        run_id=new_id(IdPrefix.RUN),
        as_of=AS_OF,
        project_id="ALPHA",
        package_id=package,
        synthetic_data=True,
        status=status,
        confidence=confidence,
        summary=f"{tool.value} {status.value}",
        findings=findings or [],
        handoff=handoffs[0] if handoffs else None,
        handoffs=handoffs,
    )


MISMATCH = Finding(
    rule="configuration.main_bus_ampacity",
    status=RuleStatus.FAIL,
    detail="Main bus ampacity mismatch: PO Rev 3 = 4000 A; approved submittal Rev B = 3200 A",
    evidence=[cite("4000 A", "po-alpha-1001-r3", 2), cite("3200 A", "sub-swgr-a-b", 4)],
)
MATCHED = Finding(
    rule="configuration.system_voltage",
    status=RuleStatus.PASS,
    detail="System voltage matches: 480Y/277V",
    evidence=[cite("480Y/277V", "po-alpha-1001-r3", 2), cite("480Y/277V", "sub-swgr-a-b", 4)],
)
MISMATCH_HANDOFF = Handoff(
    role=Role.ENGINEER_OF_RECORD,
    reason="Configuration changed after approval: main bus ampacity",
    evidence_needed="an approved resubmittal covering the PO Rev 3 configuration, or a PO "
    "revision that matches approved submittal Rev B",
    rule="R5",
)


def configuration_mismatch() -> Envelope:
    """Tool 3 on SWGR-A: the PO asks for 4000 A, the approved submittal shows 3200 A."""
    return envelope(
        ToolName.MATCH_CONFIGURATION,
        EnvelopeStatus.OK,
        [MISMATCH, MATCHED],
        [MISMATCH_HANDOFF],
    )


OPEN_NOTE = Finding(
    rule="notes.B.3",
    status=RuleStatus.UNRESOLVED,
    detail="note 3 on revision B is blocking and no closure is on file",
)
NOTE_HANDOFF = Handoff(
    role=Role.ENGINEER_OF_RECORD,
    reason="note 3 on revision B is blocking and no closure is on file",
    evidence_needed="written confirmation from the engineer of record that note 3 on "
    "revision B is fully resolved, or a revised submittal",
    question="Is note 3 ('Provide arc flash labels') resolved?",
    rule="R4",
)


def open_note() -> Envelope:
    """Tool 5: a blocking note with no closure, so the engineer of record is asked."""
    return envelope(
        ToolName.TRACK_REVIEW_NOTES, EnvelopeStatus.NEEDS_HUMAN, [OPEN_NOTE], [NOTE_HANDOFF]
    )


MISSING_SUBMITTAL = Handoff(
    role=Role.DOCUMENT_CONTROLLER,
    reason="no submittal for SWGR-A is on file",
    evidence_needed="the stamped submittal and its transmittal",
    rule="R6",
)


def missing_submittal(tool: ToolName = ToolName.CHECK_AUTHORITY) -> Envelope:
    """A specialist that abstained because no submittal is on file."""
    finding = Finding(
        rule="authority.approval", status=RuleStatus.UNRESOLVED, detail="no approval is on file"
    )
    return envelope(tool, EnvelopeStatus.NEEDS_HUMAN, [finding], [MISSING_SUBMITTAL])


R9_SCOPE = "Release limited to sections 1-2"


def ready_verdict(*, partial: bool = False, package: str = "SWGR-A") -> Envelope:
    """A check_release_readiness verdict with every rule passing on cited evidence."""
    findings = [
        Finding(
            rule=rule.value,
            status=RuleStatus.PASS,
            detail=f"{rule.value} passes on the cited record",
            evidence=[
                cite(R9_SCOPE if rule is RuleId.R9 else f"{rule.value} record", "rel-swgr-a", 1)
            ],
        )
        for rule in RuleId
    ]
    status = EnvelopeStatus.READY_PARTIAL if partial else EnvelopeStatus.READY
    return envelope(
        ToolName.CHECK_RELEASE_READINESS, status, findings, package=package, confidence=0.93
    )


def request(*envelopes: Envelope) -> DraftRequest:
    return DraftRequest(envelopes=list(envelopes))


def ready_assessment(*, partial: bool = False) -> tuple[Envelope, Envelope]:
    input_hash = hashlib.sha256(b"synthetic assessment inputs").hexdigest()
    readiness = ready_verdict(partial=partial).model_copy(
        update={"result": {"input_hash": input_hash}}
    )
    window = ReleaseWindowResult(
        clock_basis=ClockBasis.FROM_RELEASE,
        week_type=WeekType.CALENDAR,
        lead_time_weeks=[10, 14],
        ros_date=datetime(2027, 6, 1).date(),
        transit_days=10,
        transit_source=TransitSource.QUOTE,
        site_buffer_days=5,
        as_of_date=AS_OF.date(),
        factory_calendar="factory",
        site_calendar="site",
        binding_event=BindingEvent.RELEASE_TO_MANUFACTURE,
        latest_release=datetime(2027, 2, 8).date(),
        inputs=[
            WindowInput(
                name="assessment_input_hash", value=input_hash, source=InputSource.READINESS
            )
        ],
    )
    return readiness, envelope(ToolName.COMPUTE_RELEASE_WINDOW, EnvelopeStatus.OK).model_copy(
        update={"result": window.model_dump(mode="json")}
    )


def _refuse(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("a network call was attempted while drafting")


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail the test on any attempt to resolve a host, connect or send a datagram."""
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", _refuse)
    monkeypatch.setattr(socket.socket, "sendto", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    monkeypatch.setattr(socket, "getaddrinfo", _refuse)
