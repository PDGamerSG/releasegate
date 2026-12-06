"""Versioned readiness verdicts: each decision stored with its input snapshot, and replayed.

A readiness verdict is stored with everything it was decided from, the package's records
and the project policy, as one canonical snapshot whose hash is kept beside it
(:func:`releasegate_core.db.verdict_store.record_verdict`). A new decision for the same
package becomes the next version and supersedes the last one.

Replaying a verdict decides its stored snapshot again and compares the two envelopes,
ignoring only the run id, timing and model usage. Since the rules are deterministic, a
replay that differs means the code changed what it decides, or the stored snapshot was
altered; both are worth a person's attention.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from releasegate_core.db.verdict_store import record_verdict, replay_verdict
from releasegate_core.db.verdicts import Verdict
from releasegate_core.envelope import Envelope
from releasegate_core.policy import Policy
from releasegate_core.records import PackageRecords
from releasegate_core.replay import ReplayResult
from releasegate_rules.readiness import check_release_readiness


def readiness_snapshot(records: PackageRecords, policy: Policy) -> dict[str, Any]:
    """Everything a readiness decision reads, as JSON, including the policy's line index,
    since a policy citation names the YAML line of its setting."""
    return {
        "records": records.model_dump(mode="json"),
        "policy": policy.model_dump(mode="json", by_alias=True),
        "policy_lines": policy.lines,
    }


def decide_snapshot(snapshot: dict[str, Any]) -> Envelope:
    """Decide readiness again from a stored snapshot."""
    policy = Policy.model_validate(snapshot["policy"]).with_lines(snapshot.get("policy_lines", {}))
    return check_release_readiness(PackageRecords.model_validate(snapshot["records"]), policy)


def record_readiness(
    session: Session,
    envelope: Envelope,
    records: PackageRecords,
    policy: Policy,
    *,
    project_id: str,
    package_id: str,
    cause: str | None = None,
) -> Verdict:
    """Store ``envelope`` as the package's next readiness verdict, with its inputs."""
    return record_verdict(
        session,
        envelope=envelope,
        project_id=project_id,
        package_id=package_id,
        snapshot=readiness_snapshot(records, policy),
        cause=cause,
    )


def replay_readiness(session: Session, verdict_id: str) -> ReplayResult:
    """Decide a stored readiness verdict again and compare it with what was stored."""
    return replay_verdict(session, verdict_id, decide_snapshot)


__all__ = ["decide_snapshot", "readiness_snapshot", "record_readiness", "replay_readiness"]
