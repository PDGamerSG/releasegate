"""Assemble a release evidence packet without deciding or rerunning a verdict."""

from __future__ import annotations

from html import escape

from releasegate_actions.controlling_snapshot import (
    ControllingSnapshotError,
    cited_value,
    read_controlling_snapshot,
)
from releasegate_actions.templates import role_name
from releasegate_core.enums import DecisionStatus, EnvelopeStatus, EvidenceKind, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Handoff
from releasegate_core.release_evidence import (
    PacketControllingRecords,
    PacketDocument,
    PacketReference,
    PacketRun,
    ReleaseEvidencePacket,
    ReleaseEvidenceRequest,
)
from releasegate_core.snapshot import snapshot_hash


class PacketInputError(ValueError):
    """The supplied runs cannot form a packet for one package."""


def _run(envelope: Envelope) -> PacketRun:
    return PacketRun(run_id=envelope.run_id, as_of=envelope.as_of)


def _scope(envelope: Envelope) -> tuple[str | None, str | None, bool]:
    return envelope.project_id, envelope.package_id, envelope.synthetic_data


def _validate_verdict(verdict: Envelope) -> None:
    if (
        verdict.tool != ToolName.CHECK_RELEASE_READINESS
        or verdict.status.value not in DecisionStatus
        or not verdict.project_id
        or not verdict.package_id
    ):
        raise PacketInputError("Supply a package-scoped readiness verdict with a decision status.")


def _handoffs(envelope: Envelope) -> list[Handoff]:
    return envelope.handoffs or ([envelope.handoff] if envelope.handoff is not None else [])


def _controlling(envelope: Envelope, verdict: Envelope) -> PacketControllingRecords:
    if (
        envelope.tool != ToolName.RESOLVE_CONTROLLING_RECORDS
        or envelope.status not in (EnvelopeStatus.OK, EnvelopeStatus.NEEDS_HUMAN)
        or _scope(envelope) != _scope(verdict)
        or envelope.as_of != verdict.as_of
        or envelope.run_id == verdict.run_id
    ):
        raise PacketInputError(
            "Controlling records must match the verdict's package and as_of time."
        )
    try:
        records = read_controlling_snapshot(envelope).records()
    except ControllingSnapshotError as exc:
        raise PacketInputError(str(exc)) from exc
    return PacketControllingRecords(
        run=_run(envelope),
        revisions={field: cited_value(record) for field, record in records.items()},
        findings=envelope.findings,
        handoffs=_handoffs(envelope),
    )


def release_evidence_packet(request: ReleaseEvidenceRequest) -> ReleaseEvidencePacket:
    verdict, newer = request.verdict, request.newer_verdict
    _validate_verdict(verdict)
    if newer is not None:
        _validate_verdict(newer)
        if (
            _scope(newer) != _scope(verdict)
            or newer.as_of <= verdict.as_of
            or newer.run_id == verdict.run_id
        ):
            raise PacketInputError("The newer verdict must be a later run for the same package.")
    controlling = (
        _controlling(request.controlling_records, verdict)
        if request.controlling_records is not None
        else None
    )
    if newer is not None and controlling is not None and newer.run_id == controlling.run.run_id:
        raise PacketInputError("Each supplied run must have a distinct run ID.")
    references: dict[tuple[str, str], list[PacketReference]] = {}

    def cite(run_id: str, field: str, evidence: Evidence) -> None:
        if evidence.kind == EvidenceKind.DOCUMENT and evidence.doc_id and evidence.sha256:
            group = references.setdefault((evidence.doc_id, evidence.sha256), [])
            reference = PacketReference(run_id=run_id, field=field, evidence=evidence)
            if reference not in group:
                group.append(reference)

    for envelope in (verdict, request.controlling_records):
        if envelope is not None:
            for finding in envelope.findings:
                for evidence in finding.evidence:
                    cite(envelope.run_id, finding.rule, evidence)
    if controlling is not None:
        for field, observation in controlling.revisions.items():
            if observation is not None:
                cite(controlling.run.run_id, field, observation.evidence)

    return ReleaseEvidencePacket(
        verdict=verdict,
        verdict_sha256=snapshot_hash(verdict),
        controlling_records=controlling,
        superseded_by=_run(newer) if newer is not None else None,
        documents=[
            PacketDocument(doc_id=doc_id, sha256=digest, references=group)
            for (doc_id, digest), group in sorted(references.items())
        ],
    )


def _citation(evidence: Evidence) -> str:
    source = [evidence.doc_id] if evidence.doc_id else [evidence.kind.value]
    if evidence.source:
        source.append(evidence.source)
    if evidence.page is not None:
        source.append(f"page {evidence.page}")
    if evidence.bbox is not None:
        source.append(f"box {evidence.bbox}")
    if evidence.row is not None:
        source.append(f"{evidence.sheet or 'sheet'}, row {evidence.row}")
    if evidence.column:
        source.append(f"column {evidence.column}")
    if evidence.locator:
        source.append(evidence.locator)
    if evidence.sha256:
        source.append(f"SHA-256 {evidence.sha256}")
    return f"{escape(' · '.join(source))} <q>{escape(evidence.quote)}</q>"


def printable_packet(packet: ReleaseEvidencePacket) -> str:
    verdict = packet.verdict
    title = escape(f"{verdict.project_id}/{verdict.package_id}")
    freshness = "Freshness unverified."
    if packet.superseded_by is not None:
        newer = packet.superseded_by
        freshness = (
            f"Superseded by supplied run {escape(newer.run_id)} on {newer.as_of.isoformat()}."
        )
    synthetic = "<p><strong>Synthetic data</strong></p>" if verdict.synthetic_data else ""
    controls = ""
    if packet.controlling_records is not None:
        controlling = packet.controlling_records
        revisions = "".join(
            f"<li>{escape(field.replace('_', ' '))} · "
            f"{_citation(observation.evidence) if observation else 'Unknown'}</li>"
            for field, observation in controlling.revisions.items()
        )
        controls = (
            f"<h2>Controlling records</h2><p>{escape(controlling.run.run_id)}</p>"
            f"<ul>{revisions}</ul>"
        )
    findings = "".join(
        f"<section><h3>{escape(finding.rule)} · {finding.status.value}</h3>"
        f"<p>{escape(finding.detail)}</p><ul>"
        + "".join(f"<li>{_citation(evidence)}</li>" for evidence in finding.evidence)
        + "</ul></section>"
        for finding in verdict.findings
    )
    handoffs = "".join(
        f"<li><strong>{escape(role_name(handoff.role))}</strong> · {escape(handoff.reason)} "
        f"{f'<time>{handoff.due_date.isoformat()}</time>' if handoff.due_date else ''}"
        f"<p>{escape(handoff.evidence_needed)}</p></li>"
        for handoff in _handoffs(verdict)
    )
    status = verdict.status.value.replace("_", " ").capitalize()
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Release evidence · {title}</title>
<style>
body {{ color:#18202a; font: 15px/1.5 system-ui, sans-serif;
  max-width: 50rem; margin: 2rem auto; padding: 0 1rem; }}
p, li {{ overflow-wrap: anywhere; }} section {{ break-inside: avoid; }}
@media print {{ body {{ margin: 0; padding: 0; }} }}
</style></head><body>
<main><h1>Release evidence · {title}</h1>{synthetic}
<p><strong>{status}</strong> · As of {verdict.as_of.isoformat()}</p>
<p>{freshness}</p><p>{escape(verdict.summary)}</p>
<p>Run {escape(verdict.run_id)} · Verdict SHA-256 {packet.verdict_sha256}</p>
{controls}<h2>Rule findings and citations</h2>{findings}
<h2>Hand-offs</h2>{f"<ul>{handoffs}</ul>" if handoffs else "<p>No hand-offs recorded.</p>"}
</main></body></html>
"""
