"""Calendar models: every event traced to a run, hand-offs name a role, uids are stable hashes."""

import hashlib
from datetime import UTC, date, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from releasegate_core.calendar import (
    MAX_CALENDAR_ENVELOPES,
    CalendarEvent,
    CalendarEventKind,
    CalendarRequest,
    CalendarResult,
)
from releasegate_core.enums import EnvelopeStatus, Role, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence
from releasegate_core.ids import IdPrefix, new_id

RUN = new_id(IdPrefix.RUN)
UID = hashlib.sha256(b"ALPHA|SWGR-A").hexdigest()[:32] + "@releasegate"


def event(**overrides: Any) -> CalendarEvent:
    fields: dict[str, Any] = {
        "uid": UID,
        "kind": CalendarEventKind.HANDOFF_DUE,
        "date": date(2026, 12, 14),
        "project_id": "ALPHA",
        "package_id": "SWGR-A",
        "title": "SWGR-A: engineer of record to act (R5)",
        "description": "SYNTHETIC DATA. Review the Rev C resubmittal.",
        "role": Role.ENGINEER_OF_RECORD,
        "sources": [{"run_id": RUN, "tool": ToolName.CHECK_RELEASE_READINESS, "rule": "R5"}],
        "citations": [
            Evidence(
                doc_id="po-alpha-1001-r3",
                sha256=hashlib.sha256(b"po").hexdigest(),
                page=1,
                quote="Main breaker trip 4000AT",
            )
        ],
        "synthetic_data": True,
    }
    fields.update(overrides)
    return CalendarEvent.model_validate(fields)


def test_a_cited_handoff_event_is_valid() -> None:
    assert event().role is Role.ENGINEER_OF_RECORD


def test_a_handoff_event_must_name_a_role() -> None:
    with pytest.raises(ValidationError, match="role"):
        event(role=None)


def test_a_release_event_may_have_no_role() -> None:
    assert event(kind=CalendarEventKind.LATEST_RELEASE, role=None).role is None


def test_an_event_needs_a_source() -> None:
    with pytest.raises(ValidationError):
        event(sources=[])


def test_a_source_run_id_must_be_a_run() -> None:
    with pytest.raises(ValidationError):
        event(sources=[{"run_id": new_id(IdPrefix.DRAFT), "tool": ToolName.COMPUTE_RELEASE_WINDOW}])


@pytest.mark.parametrize("uid", ["abc", UID.upper(), UID.replace("@releasegate", "@example")])
def test_the_uid_must_be_a_hash(uid: str) -> None:
    with pytest.raises(ValidationError, match="uid"):
        event(uid=uid)


def test_a_result_refuses_duplicate_uids() -> None:
    with pytest.raises(ValidationError, match="unique"):
        CalendarResult(
            name="ALPHA",
            as_of=datetime(2026, 12, 7, tzinfo=UTC),
            events=[event(), event(date=date(2026, 12, 20))],
            synthetic_data=True,
        )


def envelope() -> Envelope:
    return Envelope(
        tool=ToolName.COMPUTE_RELEASE_WINDOW,
        run_id=RUN,
        as_of=datetime(2026, 12, 7, tzinfo=UTC),
        synthetic_data=True,
        status=EnvelopeStatus.OK,
        confidence=0.95,
        summary="window",
    )


def test_a_request_holds_one_to_the_maximum_of_envelopes() -> None:
    assert len(CalendarRequest(envelopes=[envelope()]).envelopes) == 1
    with pytest.raises(ValidationError):
        CalendarRequest(envelopes=[])
    with pytest.raises(ValidationError):
        CalendarRequest(envelopes=[envelope()] * (MAX_CALENDAR_ENVELOPES + 1))
