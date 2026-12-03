"""Record, look up and replay versioned verdicts."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from releasegate_core.db.verdicts import Run, Verdict
from releasegate_core.enums import ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.replay import Decide, ReplayResult, replay
from releasegate_core.snapshot import canonical_json, snapshot_hash


class VerdictNotFoundError(LookupError):
    pass


def record_run(session: Session, envelope: Envelope) -> Run:
    """Store the run metadata of one specialist call (idempotent on run id)."""
    existing = session.get(Run, envelope.run_id)
    if existing is not None:
        return existing
    run = Run(
        id=envelope.run_id,
        tool=envelope.tool,
        project_id=None,
        package_id=None,
        started_at=envelope.as_of,
        timing_ms=envelope.timing_ms,
        input_tokens=sum(u.input_tokens for u in envelope.model_usage),
        output_tokens=sum(u.output_tokens for u in envelope.model_usage),
        cost_usd=Decimal(str(envelope.total_cost_usd)),
        model_usage=[u.model_dump(mode="json") for u in envelope.model_usage],
        status=envelope.status,
    )
    session.add(run)
    session.flush()
    return run


def latest_verdict(session: Session, package_id: str, tool: ToolName) -> Verdict | None:
    return session.scalars(
        select(Verdict)
        .where(Verdict.package_id == package_id, Verdict.tool == tool)
        .order_by(Verdict.version.desc())
        .limit(1)
    ).first()


def record_verdict(
    session: Session,
    *,
    envelope: Envelope,
    project_id: str,
    package_id: str,
    snapshot: dict[str, Any],
    cause: str | None = None,
) -> Verdict:
    """Store a new verdict version. The previous version, if any, is superseded."""
    record_run(session, envelope)
    previous = latest_verdict(session, package_id, envelope.tool)
    current_max = session.scalar(
        select(func.max(Verdict.version)).where(
            Verdict.package_id == package_id, Verdict.tool == envelope.tool
        )
    )
    frozen_snapshot: dict[str, Any] = json.loads(canonical_json(snapshot))
    verdict = Verdict(
        id=new_id(IdPrefix.VERDICT),
        run_id=envelope.run_id,
        project_id=project_id,
        package_id=package_id,
        tool=envelope.tool,
        version=(current_max or 0) + 1,
        as_of=envelope.as_of,
        input_snapshot_hash=snapshot_hash(frozen_snapshot),
        input_snapshot=frozen_snapshot,
        status=envelope.status,
        confidence=envelope.confidence,
        envelope=envelope.model_dump(mode="json", by_alias=True),
        supersedes_id=previous.id if previous is not None else None,
        cause=cause,
    )
    session.add(verdict)
    session.flush()
    return verdict


def replay_verdict(session: Session, verdict_id: str, decide: Decide) -> ReplayResult:
    verdict = session.get(Verdict, verdict_id)
    if verdict is None:
        raise VerdictNotFoundError(verdict_id)
    return replay(verdict.input_snapshot, verdict.input_snapshot_hash, verdict.envelope, decide)
