"""Shared projection of controlling-record results for read-only views."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ValidationError

from releasegate_core.enums import EvidenceKind
from releasegate_core.envelope import Envelope
from releasegate_core.records import Grounded, PoRevision, SubmittalRevision

type Record = PoRevision | SubmittalRevision
type Resolution = Literal["resolved", "ambiguous", "missing"]


class ControllingSnapshotError(ValueError):
    """The embedded controlling-record result is invalid for its envelope."""


class _Po(BaseModel):
    status: Resolution
    latest: PoRevision | None
    controlling: PoRevision | None


class _Submittal(BaseModel):
    status: Resolution
    latest: SubmittalRevision | None
    reviewed: SubmittalRevision | None


class ControllingSnapshot(BaseModel):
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


def read_controlling_snapshot(envelope: Envelope) -> ControllingSnapshot:
    try:
        result = ControllingSnapshot.model_validate(envelope.result)
    except ValidationError as exc:
        raise ControllingSnapshotError(
            "A controlling-record result is incomplete or invalid."
        ) from exc
    if (result.project_id, result.package_id, result.as_of) != (
        envelope.project_id,
        envelope.package_id,
        envelope.as_of,
    ):
        raise ControllingSnapshotError(
            "The controlling-record result must match its envelope scope."
        )
    return result


def cited_value(record: Record | None, attribute: str | None = None) -> Grounded[str] | None:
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
