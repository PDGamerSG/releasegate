"""``POST /v1/ingest``: a package's documents in, its cited records out."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from releasegate_api import ingest
from releasegate_core.records import PackageRecords

ROOT = Path(__file__).resolve().parents[3]
GEN_1 = ROOT / "data" / "synthetic" / "ALPHA" / "GEN-1"
FORM = {"project_id": "ALPHA", "package_id": "GEN-1", "as_of": "2026-12-07"}


def _files(*paths: Path) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("files", (p.name, p.read_bytes(), "application/octet-stream")) for p in paths]


def test_upload_gives_the_envelope_and_records(client: TestClient) -> None:
    response = client.post(
        "/v1/ingest",
        data={**FORM, "synthetic_data": "true"},
        files=_files(*sorted(GEN_1.iterdir())),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["envelope"]["schema"] == "releasegate/1.0"
    assert body["envelope"]["tool"] == "ingest_documents"
    assert body["envelope"]["status"] == "ok"
    records = PackageRecords.model_validate(body["result"]["records"])
    assert records.as_of.isoformat() == "2026-12-07T12:00:00+00:00"
    assert records.synthetic_data is True
    assert len(records.po_revisions) == 1
    assert [c.closes for c in records.note_closures] == [True]


def test_duplicate_upload_is_read_once(client: TestClient) -> None:
    po = GEN_1 / "PO-ALPHA-1015_rev0.pdf"
    files = [*_files(po), ("files", ("PO copy.pdf", po.read_bytes(), "application/pdf"))]
    body = client.post("/v1/ingest", data=FORM, files=files).json()
    assert [f["duplicate_of"] is not None for f in body["result"]["files"]] == [False, True]
    assert len(body["result"]["records"]["po_revisions"]) == 1


def test_a_package_type_that_cannot_be_inferred_is_a_problem(client: TestClient) -> None:
    response = client.post(
        "/v1/ingest",
        data={**FORM, "package_id": "Lot 7"},
        files=_files(GEN_1 / "gen-1-comment-1-2.eml"),
    )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"].endswith("/package-type-unknown")


def test_as_of_without_a_zone_is_refused(client: TestClient) -> None:
    response = client.post(
        "/v1/ingest",
        data={**FORM, "as_of": "2026-12-07T09:00:00"},
        files=_files(GEN_1 / "gen-1-comment-1-2.eml"),
    )
    assert response.status_code == 422
    assert "time zone" in response.json()["detail"]


def test_too_many_files_and_too_large_files_are_refused(client: TestClient) -> None:
    email = GEN_1 / "gen-1-comment-1-2.eml"
    many = _files(email) * (ingest.MAX_FILES + 1)
    assert client.post("/v1/ingest", data=FORM, files=many).status_code == 413
    big = [("files", ("big.pdf", b"%PDF" + b"0" * ingest.MAX_FILE_BYTES, "application/pdf"))]
    response = client.post("/v1/ingest", data=FORM, files=big)
    assert response.status_code == 413
    assert response.json()["type"].endswith("/upload-too-large")


def test_missing_files_are_a_validation_problem(client: TestClient) -> None:
    response = client.post("/v1/ingest", data=FORM)
    assert response.status_code == 422
