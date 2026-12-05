"""Compare cited observations without re-running specialists or deciding readiness."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ValidationError

from releasegate_core.enums import EnvelopeStatus, EvidenceKind, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.records import Grounded, PoRevision, SubmittalRevision
from releasegate_core.revision_comparison import (
    RevisionChange,
    RevisionComparison,
    RevisionComparisonRequest,
    RevisionRun,
)

type Record = PoRevision | SubmittalRevision
type Resolution = Literal["resolved", "ambiguous", "missing"]


class RevisionComparisonError(ValueError):
    """The submitted envelopes do not describe two comparable snapshots."""


# Only the fields used by the comparison are read from each specialist result.
class _Po(BaseModel):
    status: Resolution
    latest: PoRevision | None
    controlling: PoRevision | None


class _Submittal(BaseModel):
    status: Resolution
    latest: SubmittalRevision | None
    reviewed: SubmittalRevision | None


class _Snapshot(BaseModel):
    project_id: str
    package_id: str
    as_of: AwareDatetime
    po: _Po
    submittal: _Submittal

    def records(self) -> dict[str, Record | None]:
        return {
            "latest_po": self.po.latest if self.po.status == "resolved" else None,
            "controlling_po": self.po.controlling if self.po.status == "resolved" else None,
            "latest_submittal": self.submittal.latest
            if self.submittal.status == "resolved"
            else None,
            "reviewed_submittal": self.submittal.reviewed
            if self.submittal.status == "resolved"
            else None,
        }


def _snapshot(envelope: Envelope) -> _Snapshot:
    try:
        result = _Snapshot.model_validate(envelope.result)
    except ValidationError as exc:
        raise RevisionComparisonError(
            "A controlling-record result is incomplete or invalid."
        ) from exc
    if (result.project_id, result.package_id, result.as_of) != (
        envelope.project_id,
        envelope.package_id,
        envelope.as_of,
    ):
        raise RevisionComparisonError(
            "The controlling-record result must match its envelope scope."
        )
    return result


def _run(envelope: Envelope) -> RevisionRun:
    return RevisionRun(
        run_id=envelope.run_id,
        as_of=envelope.as_of,
        status=envelope.status,
        findings=envelope.findings,
        handoffs=envelope.handoffs or ([envelope.handoff] if envelope.handoff is not None else []),
    )


def _cited(record: Record | None, attribute: str | None = None) -> Grounded[str] | None:
    if record is None:
        return None
    observation = record.revision if attribute is None else record.attributes.get(attribute)
    if (
        observation is not None
        and observation.evidence.kind is EvidenceKind.DOCUMENT
        and observation.evidence.doc_id == record.doc_id
        and observation.evidence.sha256 == record.revision.evidence.sha256
    ):
        return observation
    return None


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

    older_records = _snapshot(before).records()
    newer_records = _snapshot(after).records()
    changes: list[RevisionChange] = []
    for field, older in older_records.items():
        newer = newer_records[field]
        changes.extend(_change(field, _cited(older), _cited(newer), revision=True))
        if field in ("controlling_po", "reviewed_submittal"):
            attributes = set(older.attributes if older is not None else ())
            attributes.update(newer.attributes if newer is not None else ())
            for name in sorted(attributes):
                changes.extend(_change(f"{field}.{name}", _cited(older, name), _cited(newer, name)))

    return RevisionComparison(
        project_id=project,
        package_id=package,
        synthetic_data=before.synthetic_data,
        before=_run(before),
        after=_run(after),
        changes=changes,
    )
