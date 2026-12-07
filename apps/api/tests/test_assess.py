"""``POST /v1/assess``: a package's files in, its release decision out."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
ALPHA = ROOT / "data" / "synthetic" / "ALPHA"
FORM = {"project_id": "ALPHA", "package_id": "SWGR-A", "as_of": "2026-12-07T03:30:00Z"}


def _files(*leave_out: str, package: str = "SWGR-A") -> list[tuple[str, tuple[str, bytes, str]]]:
    paths = sorted((ALPHA / "project").iterdir()) + sorted((ALPHA / package).iterdir())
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


@pytest.mark.parametrize("alter_quote", [False, True], ids=["authentic", "altered"])
def test_rest_drafts_withhold_release_from_supplied_envelopes(
    client: TestClient, alter_quote: bool
) -> None:
    assessment = client.post(
        "/v1/assess",
        data={**FORM, "package_id": "UPS-1", "as_of": "2026-08-12", "synthetic_data": "true"},
        files=_files("_scanned", package="UPS-1"),
    )
    assert assessment.status_code == 200, assessment.text
    body = assessment.json()
    assert body["decision"] == "ready"
    assert body["window"]["status"] == "ok"
    assert any(d["kind"] == "release_letter" for d in body["drafts"]["result"]["drafts"])
    readiness = body["readiness"]
    if alter_quote:
        readiness["findings"][0]["evidence"][0]["quote"] = "Invented synthetic quote"

    response = client.post("/v1/drafts", json={"envelopes": [readiness, body["window"]]})

    assert response.status_code == 200, response.text
    out = response.json()
    assert all(d["kind"] != "release_letter" for d in out["result"]["drafts"])
    assert "Invented synthetic quote" not in response.text
    assert "only by assess_package" in out["result"]["withheld"][0]
    assert out["handoff"]["role"] == "buyer"
