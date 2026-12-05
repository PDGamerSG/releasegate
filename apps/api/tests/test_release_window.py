"""POST /v1/release-window: the library envelope with the project's policy, and refused
input as problem responses."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from releasegate_api.app import create_app
from releasegate_core.enums import ClockBasis, EnvelopeStatus
from releasegate_core.policy import load_policy
from releasegate_schedule.window import compute_release_window

from .conftest import make_settings
from .schedule_inputs import POLICIES, as_json, swgr_a, verdict

ROUTE = "/v1/release-window"
RUN_FIELDS = {"run_id", "timing_ms"}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(tmp_path, policies_dir=POLICIES))) as test_client:
        yield test_client


def test_the_route_returns_the_library_envelope(client: TestClient) -> None:
    records = swgr_a()
    response = client.post(ROUTE, json={"records": as_json(records)})
    assert response.status_code == 200
    served = response.json()
    policy = load_policy(POLICIES / "alpha.yaml", relative_to=POLICIES.parent)
    direct = as_json(compute_release_window(records, policy))
    assert {k: v for k, v in served.items() if k not in RUN_FIELDS} == {
        k: v for k, v in direct.items() if k not in RUN_FIELDS
    }
    assert served["tool"] == "compute_release_window"
    assert served["synthetic_data"] is True
    assert served["result"]["latest_release"] == "2026-12-16"
    assert served["result"]["optimistic_release"] == "2027-01-27"
    assert served["result"]["slack_days"] == 9
    assert served["result"]["schedule_activity"]["total_float_days"] == 42


def test_a_blocked_verdict_moves_the_window_to_the_resubmittal(client: TestClient) -> None:
    records = swgr_a(basis=ClockBasis.FROM_DRAWING_APPROVAL)
    blocked = verdict(EnvelopeStatus.BLOCKED, "R5")
    response = client.post(ROUTE, json={"records": as_json(records), "readiness": as_json(blocked)})
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["binding_event"] == "resubmittal"
    assert result["latest_release"] == "2026-12-02"
    assert result["window_closed"] is True


def test_an_unstated_clock_basis_asks_the_supplier(client: TestClient) -> None:
    response = client.post(ROUTE, json={"records": as_json(swgr_a(basis=None))})
    assert response.status_code == 200
    served = response.json()
    assert served["status"] == "needs_human"
    assert served["handoff"]["role"] == "supplier"
    assert "receipt of order" in served["handoff"]["question"]
    assert served["result"]["latest_release"] is None


def test_a_verdict_for_another_package_is_an_input_problem(client: TestClient) -> None:
    other = verdict(EnvelopeStatus.READY, package="UPS-1")
    response = client.post(ROUTE, json={"records": as_json(swgr_a()), "readiness": as_json(other)})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    problem = response.json()
    assert problem["type"].endswith("/release-window-input")
    assert "UPS-1" in problem["detail"]


def test_a_project_without_a_policy_is_refused(client: TestClient) -> None:
    response = client.post(ROUTE, json={"records": as_json(swgr_a(project="NOPE"))})
    assert response.status_code == 404
    problem = response.json()
    assert problem["type"].endswith("/policy-not-found")
    assert "No release policy" in problem["detail"]


def test_a_project_id_with_a_path_in_it_is_refused(client: TestClient) -> None:
    response = client.post(ROUTE, json={"records": as_json(swgr_a(project="../ALPHA"))})
    assert response.status_code == 422
    assert "is not a project id" in response.json()["detail"]


def test_a_policy_filed_under_another_project_is_refused(tmp_path: Path) -> None:
    policies = tmp_path / "policies"
    policies.mkdir()
    shutil.copy(POLICIES / "alpha.yaml", policies / "beta.yaml")
    with TestClient(create_app(make_settings(tmp_path, policies_dir=policies))) as client:
        response = client.post(ROUTE, json={"records": as_json(swgr_a(project="BETA"))})
    assert response.status_code == 500
    assert "is for project ALPHA" in response.json()["detail"]


def test_records_are_required(client: TestClient) -> None:
    assert client.post(ROUTE, json={}).status_code == 422
