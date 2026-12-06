"""Portable evidence index for a supplied readiness result."""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict

from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.records import Grounded


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ReleaseEvidenceRequest(_Frozen):
    verdict: Envelope
    controlling_records: Envelope | None = None
    newer_verdict: Envelope | None = None


class PacketRun(_Frozen):
    run_id: str
    as_of: AwareDatetime


class PacketReference(_Frozen):
    run_id: str
    field: str
    evidence: Evidence


class PacketDocument(_Frozen):
    doc_id: str
    sha256: str
    references: list[PacketReference]


class PacketControllingRecords(_Frozen):
    run: PacketRun
    revisions: dict[str, Grounded[str] | None]
    findings: list[Finding]
    handoffs: list[Handoff]


class ReleaseEvidencePacket(_Frozen):
    verdict: Envelope
    verdict_sha256: str
    controlling_records: PacketControllingRecords | None
    superseded_by: PacketRun | None
    """The newer supplied run, if any. Absent means freshness is unverified."""
    documents: list[PacketDocument]
