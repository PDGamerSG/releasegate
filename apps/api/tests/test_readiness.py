"""POST /v1/readiness: the readiness envelope of a records snapshot under the project policy."""

from __future__ import annotations

import hashlib
import shutil
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from releasegate_api.app import create_app
from releasegate_core.enums import Disposition, PackageType
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence
from releasegate_core.records import Grounded, PackageRecords, PoRevision, Stamp, SubmittalRevision

from .conftest import make_settings

POLICIES = Path(__file__).resolve().parents[3] / "policies"
SUBMITTAL = "26 23 00-001"


def g[T](value: T, quote: str, doc: str) -> Grounded[T]:
    sha = hashlib.sha256(doc.encode()).hexdigest()
    return Grounded[T](value=value, evidence=Evidence(doc_id=doc, sha256=sha, page=1, quote=quote))


def records(*, executed: bool = True, project: str = "ALPHA") -> dict[str, Any]:
    """Synthetic SWGR-A: one PO revision and an approved submittal revision B."""
    po = "po-alpha-1001-r1"
    stamp = "stamp-swgr-a-b"
    snapshot = PackageRecords(
        project_id="ALPHA",
        package_id="SWGR-A",
        package_type=PackageType.SWITCHGEAR,
        as_of=datetime(2026, 12, 4, 4, 30, tzinfo=UTC),
        synthetic_data=True,
        po_revisions=[
            PoRevision(
                doc_id=po,
                po_number=g("PO-ALPHA-1001", "PO-ALPHA-1001", po),
                revision=g("1", "Revision 1", po),
                revision_date=g(date(2026, 6, 1), "2026-06-01", po),
                executed=g(executed, "Signed", po),
            )
        ],
        submittal_revisions=[
            SubmittalRevision(
                doc_id="sub-swgr-a-b",
                submittal_number=g(SUBMITTAL, SUBMITTAL, "sub-swgr-a-b"),
                revision=g("B", "Rev B", "sub-swgr-a-b"),
                revision_date=g(date(2026, 7, 1), "2026-07-01", "sub-swgr-a-b"),
            )
        ],
        stamps=[
            Stamp(
                doc_id=stamp,
                submittal_number=g(SUBMITTAL, SUBMITTAL, stamp),
                applies_to_revision=g("B", "Rev B", stamp),
                disposition=g(Disposition.APPROVED, "NO EXCEPTIONS TAKEN", stamp),
                stamp_date=g(date(2026, 8, 3), "2026-08-03", stamp),
            )
        ],
    )
    data = snapshot.model_dump(mode="json")
    data["project_id"] = project
    return data


@pytest.fixture
def api(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(tmp_path, policies_dir=POLICIES))) as client:
        yield client


def test_a_snapshot_is_decided_under_its_project_policy(api: TestClient) -> None:
    response = api.post("/v1/readiness", json=records())
    assert response.status_code == 200, response.text
    body = response.json()
    envelope = Envelope.model_validate(body)
    assert body["schema"] == "releasegate/1.0"
    assert envelope.tool.value == "check_release_readiness"
    assert envelope.status.value in {"needs_human", "blocked"}
    assert envelope.handoff is not None
    assert envelope.synthetic_data is True
    assert body["result"]["policy_source"] == "policies/alpha.yaml"
    statuses = {f["rule"]: f["status"] for f in body["findings"]}
    assert (statuses["R1"], statuses["R2"], statuses["R3"]) == ("pass", "pass", "pass")


def test_an_unsigned_latest_po_is_blocked(api: TestClient) -> None:
    body = api.post("/v1/readiness", json=records(executed=False)).json()
    assert body["status"] == "blocked"
    assert "R1" in body["result"]["decision"]["failing"]
    assert body["handoff"]["role"] == "buyer"


def test_a_project_without_a_policy_is_not_found(api: TestClient) -> None:
    response = api.post("/v1/readiness", json=records(project="OMEGA"))
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"].endswith("/policy-not-found")
    assert "No release policy for project 'OMEGA'" in response.json()["detail"]


def test_a_project_id_with_a_path_in_it_is_refused(api: TestClient) -> None:
    response = api.post("/v1/readiness", json=records(project="../ALPHA"))
    assert response.status_code == 422
    assert response.json()["type"].endswith("/invalid-project")


def test_records_whose_project_id_differs_from_the_policy_are_refused(api: TestClient) -> None:
    response = api.post("/v1/readiness", json=records(project="alpha"))
    assert response.status_code == 422
    assert response.json()["type"].endswith("/readiness-input")


def test_a_policy_filed_under_the_wrong_project_is_a_server_problem(tmp_path: Path) -> None:
    policies = tmp_path / "policies"
    policies.mkdir()
    shutil.copy(POLICIES / "alpha.yaml", policies / "beta.yaml")
    app = create_app(make_settings(tmp_path, policies_dir=policies))
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/v1/readiness", json=records(project="BETA"))
    assert response.status_code == 500
    assert "is for project ALPHA" in response.json()["detail"]


def test_records_that_break_the_schema_are_refused(api: TestClient) -> None:
    response = api.post("/v1/readiness", json={"project_id": "ALPHA"})
    assert response.status_code == 422
    assert response.json()["type"].endswith("/validation-error")
