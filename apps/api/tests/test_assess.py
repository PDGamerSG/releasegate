"""``POST /v1/assess``: a package's files in, its release decision out."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
ALPHA = ROOT / "data" / "synthetic" / "ALPHA"
FORM = {"project_id": "ALPHA", "package_id": "SWGR-A", "as_of": "2026-12-07T03:30:00Z"}


def _files(*leave_out: str) -> list[tuple[str, tuple[str, bytes, str]]]:
    paths = sorted((ALPHA / "project").iterdir()) + sorted((ALPHA / "SWGR-A").iterdir())
    return [
        ("files", (p.name, p.read_bytes(), "application/octet-stream"))
        for p in paths
        if not any(part in p.name for part in leave_out)
    ]


def test_one_upload_gives_the_decision_and_every_envelope(client: TestClient) -> None:
    response = client.post(
        "/v1/assess", data={**FORM, "synthetic_data": "true"}, files=_files("rev3")
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["decision"] == "ready"
    assert body["synthetic_data"] is True
    for key, tool in (
        ("ingest", "ingest_documents"),
        ("readiness", "check_release_readiness"),
        ("configuration", "match_configuration"),
        ("window", "compute_release_window"),
        ("drafts", "draft_actions"),
    ):
        assert body[key]["tool"] == tool
    assert body["model_cost_usd"] == 0


def test_a_missing_review_is_needs_human(client: TestClient) -> None:
    body = client.post("/v1/assess", data=FORM, files=_files("rev3", "reviewed", "RT-SWGR")).json()
    assert body["decision"] == "needs_human"


def test_owner_furnished_assessment_requires_owner_approval(client: TestClient) -> None:
    response = client.post(
        "/v1/assess", data={**FORM, "owner_furnished": "true"}, files=_files("rev3")
    )
    assert response.status_code == 200, response.text
    out = response.json()
    assert out["decision"] == "blocked"
    assert any(f["code"] == "R6.role_missing" for f in out["readiness"]["findings"])


def test_a_project_with_no_policy_is_a_problem(client: TestClient) -> None:
    response = client.post("/v1/assess", data={**FORM, "project_id": "OMEGA"}, files=_files("rev3"))
    assert response.status_code == 404
    assert response.json()["type"].endswith("/policy-not-found")
