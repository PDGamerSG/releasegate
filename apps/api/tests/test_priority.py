"""POST /v1/priority: verdicts and windows of any projects ranked by SPEC §7.2, and
refused input as problem responses."""

from __future__ import annotations

from fastapi.testclient import TestClient

from releasegate_core.enums import EnvelopeStatus, ToolName
from releasegate_core.policy import load_policy
from releasegate_schedule.window import compute_release_window

from .schedule_inputs import POLICIES, as_json, swgr_a, verdict

ROUTE = "/v1/priority"


def test_a_verdict_and_its_window_make_one_row(client: TestClient) -> None:
    policy = load_policy(POLICIES / "alpha.yaml", relative_to=POLICIES.parent)
    window = compute_release_window(swgr_a(), policy)
    envelopes = [as_json(verdict(EnvelopeStatus.BLOCKED, "R5")), as_json(window)]
    response = client.post(ROUTE, json={"envelopes": envelopes})
    assert response.status_code == 200
    served = response.json()
    assert served["tool"] == "rank_release_priority"
    assert served["project_id"] == "ALPHA"
    [row] = served["result"]["rows"]
    assert row["rank"] == 1
    assert row["package_id"] == "SWGR-A"
    assert row["status"] == "blocked"
    assert row["owner_role"] == "engineer_of_record"
    assert row["due_date"] == "2026-12-14"
    assert row["slack_days"] == 9
    assert row["total_float_days"] == 42
    assert row["evidence"]


def test_the_ranking_spans_projects(client: TestClient) -> None:
    envelopes = [
        as_json(verdict(EnvelopeStatus.READY, package="UPS-1")),
        as_json(verdict(EnvelopeStatus.BLOCKED, "R5", package="GEN-9", project="BETA")),
        as_json(verdict(EnvelopeStatus.NEEDS_HUMAN, "R3", package="SWGR-A")),
    ]
    response = client.post(ROUTE, json={"envelopes": envelopes})
    assert response.status_code == 200
    served = response.json()
    assert served["project_id"] is None
    assert served["result"]["projects"] == ["ALPHA", "BETA"]
    order = [(row["project_id"], row["package_id"]) for row in served["result"]["rows"]]
    assert order == [("BETA", "GEN-9"), ("ALPHA", "SWGR-A"), ("ALPHA", "UPS-1")]


def test_another_tool_is_an_input_problem(client: TestClient) -> None:
    wrong = verdict(EnvelopeStatus.READY).model_copy(
        update={"tool": ToolName.CHECK_AUTHORITY, "status": EnvelopeStatus.OK}
    )
    response = client.post(ROUTE, json={"envelopes": [as_json(wrong)]})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    problem = response.json()
    assert problem["type"].endswith("/priority-input")
    assert "check_authority" in problem["detail"]


def test_two_verdicts_for_one_package_are_refused(client: TestClient) -> None:
    envelopes = [as_json(verdict(EnvelopeStatus.READY)), as_json(verdict(EnvelopeStatus.READY))]
    response = client.post(ROUTE, json={"envelopes": envelopes})
    assert response.status_code == 422
    assert response.json()["type"].endswith("/priority-input")


def test_an_empty_list_is_refused(client: TestClient) -> None:
    assert client.post(ROUTE, json={"envelopes": []}).status_code == 422
