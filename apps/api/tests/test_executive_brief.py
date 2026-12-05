from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from releasegate_api.app import create_app
from releasegate_core.enums import EnvelopeStatus, Role, RuleId, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id

from .conftest import make_settings
from .test_calendar import cite, window

ROUTE = "/v1/executive-brief"


def verdict(day: int, summary: str) -> dict[str, Any]:
    return Envelope(
        tool=ToolName.CHECK_RELEASE_READINESS,
        run_id=new_id(IdPrefix.RUN),
        as_of=datetime(2026, 12, day, tzinfo=UTC),
        project_id="ALPHA",
        package_id="SWGR-A",
        synthetic_data=True,
        status=EnvelopeStatus.BLOCKED,
        confidence=0.9,
        summary=summary,
        findings=[
            Finding(
                rule="R5",
                status=RuleStatus.FAIL,
                detail="PO bus increased to 4000 A.",
                evidence=[cite("4000 A", "po-alpha-1001-r3", 2)],
            )
        ],
        handoff=Handoff(
            role=Role.ENGINEER_OF_RECORD,
            reason="The approved submittal specifies a 3200 A bus.",
            evidence_needed="An approved resubmittal showing the 4000 A main bus.",
            due_date=date(2026, 12, 13),
        ),
    ).model_dump(mode="json")


@pytest.fixture
def brief_client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(make_settings(tmp_path, executive_brief_enabled=True)))


def test_brief_uses_current_verdict_and_cited_release_window(brief_client: TestClient) -> None:
    older = verdict(6, "Older decision.")
    now = verdict(7, "Configuration change blocks release.")
    release = window(latest="2026-12-13")
    inputs = {"envelopes": [release, older, now]}

    response = brief_client.post(ROUTE, json=inputs)
    assert response.status_code == 200
    result = response.json()
    assert result["week_starts"] == "2026-12-07"
    assert result["week_ends"] == "2026-12-13"
    assert result["synthetic_data"] is True
    (row,) = result["packages"]
    assert row["run_id"] == now["run_id"]
    assert row["status"] == "blocked"
    assert row["handoffs"][0]["role"] == "engineer_of_record"
    assert row["findings"][0]["evidence"][0]["quote"] == "4000 A"
    assert row["window"]["run_id"] == release["run_id"]
    assert row["window"]["days_left"] == 6
    assert row["window"]["due_this_week"] is True

    email = brief_client.post(f"{ROUTE}/text", json=inputs)
    assert email.status_code == 200
    assert email.headers["content-type"].startswith("text/plain")
    assert "SYNTHETIC DATA" in email.text
    assert "Older decision" not in email.text
    assert now["run_id"] in email.text
    assert release["run_id"] in email.text
    assert "4000 A" in email.text
    assert "6 days left" in email.text


def test_email_keeps_partial_release_scope_visible(brief_client: TestClient) -> None:
    partial = verdict(7, "Partial release decision recorded.")
    partial["status"] = "ready_partial"
    partial["findings"] = [
        Finding(
            rule=rule.value,
            status=RuleStatus.PASS,
            detail="Written authorization covers sections 1 and 2 only.",
            evidence=[cite("Sections 1 and 2 only", "sample-release-authorization")],
        ).model_dump(mode="json")
        for rule in RuleId
    ]
    response = brief_client.post(f"{ROUTE}/text", json={"envelopes": [partial]})
    assert response.status_code == 200
    assert "Written authorization covers sections 1 and 2 only." in response.text


def test_unsupported_deadline_stays_unknown(brief_client: TestClient) -> None:
    release = window()
    release["findings"] = []
    result = brief_client.post(ROUTE, json={"envelopes": [verdict(7, "Blocked."), release]})
    assert result.status_code == 200
    assert result.json()["packages"][0]["window"] is None


def test_same_time_competing_verdicts_are_rejected(brief_client: TestClient) -> None:
    inputs = {"envelopes": [verdict(7, "First recorded run."), verdict(7, "Competing run.")]}
    assert brief_client.post(ROUTE, json=inputs).status_code == 422


def test_preview_requires_opt_in(client: TestClient) -> None:
    assert client.post(ROUTE, json={"envelopes": [verdict(7, "Blocked.")]}).status_code == 404
