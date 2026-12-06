"""Compare cited observations without re-running specialists or deciding readiness."""

from __future__ import annotations

from releasegate_actions.controlling_snapshot import (
    ControllingSnapshotError,
    cited_value,
    read_controlling_snapshot,
)
from releasegate_core.enums import EnvelopeStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.records import Grounded
from releasegate_core.revision_comparison import (
    RevisionChange,
    RevisionComparison,
    RevisionComparisonRequest,
    RevisionRun,
)


class RevisionComparisonError(ValueError):
    """The submitted envelopes do not describe two comparable snapshots."""


def _run(envelope: Envelope) -> RevisionRun:
    return RevisionRun(
        run_id=envelope.run_id,
        as_of=envelope.as_of,
        status=envelope.status,
        findings=envelope.findings,
        handoffs=envelope.handoffs or ([envelope.handoff] if envelope.handoff is not None else []),
    )


def _change(
    field: str,
    before: Grounded[str] | None,
    after: Grounded[str] | None,
    *,
    revision: bool = False,
) -> list[RevisionChange]:
    if before is None or after is None:
        return [RevisionChange(field=field, status="unknown", before=before, after=after)]
    same_value = (before.value, before.unit) == (after.value, after.unit)
    if same_value and (not revision or before.evidence.sha256 == after.evidence.sha256):
        return []
    return [RevisionChange(field=field, status="changed", before=before, after=after)]


def compare_revisions(request: RevisionComparisonRequest) -> RevisionComparison:
    """Show observed revisions and value differences, preserving incomplete evidence."""
    before, after = sorted(request.snapshots, key=lambda envelope: envelope.as_of)
    if any(
        e.tool is not ToolName.RESOLVE_CONTROLLING_RECORDS
        or e.status not in (EnvelopeStatus.OK, EnvelopeStatus.NEEDS_HUMAN)
        for e in (before, after)
    ):
        raise RevisionComparisonError("Supply two resolve_controlling_records envelopes.")
    if before.as_of == after.as_of or before.run_id == after.run_id:
        raise RevisionComparisonError("Snapshots must be separate runs with distinct as_of times.")
    project, package = before.project_id, before.package_id
    if not project or not package or (project, package) != (after.project_id, after.package_id):
        raise RevisionComparisonError("Both snapshots must name the same project and package.")
    if before.synthetic_data != after.synthetic_data:
        raise RevisionComparisonError("Snapshots must agree on whether their data is synthetic.")

    try:
        older_records = read_controlling_snapshot(before).records()
        newer_records = read_controlling_snapshot(after).records()
    except ControllingSnapshotError as exc:
        raise RevisionComparisonError(str(exc)) from exc
    changes: list[RevisionChange] = []
    for field, older in older_records.items():
        newer = newer_records[field]
        changes.extend(_change(field, cited_value(older), cited_value(newer), revision=True))
        if field in ("controlling_po", "reviewed_submittal"):
            attributes = set(older.attributes if older is not None else ())
            attributes.update(newer.attributes if newer is not None else ())
            for name in sorted(attributes):
                changes.extend(
                    _change(f"{field}.{name}", cited_value(older, name), cited_value(newer, name))
                )

    return RevisionComparison(
        project_id=project,
        package_id=package,
        synthetic_data=before.synthetic_data,
        before=_run(before),
        after=_run(after),
        changes=changes,
    )
