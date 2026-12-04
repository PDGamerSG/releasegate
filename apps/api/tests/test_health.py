"""Liveness and readiness probes."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from releasegate_api.app import create_app
from releasegate_api.problems import MEDIA_TYPE

from .conftest import make_settings


def test_healthz_reports_service_and_version(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "releasegate-api"
    assert body["version"]


def test_readyz_is_ready_when_database_and_storage_answer(client: TestClient) -> None:
    response = client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert {check["name"]: check["ok"] for check in body["checks"]} == {
        "database": True,
        "storage": True,
    }


def test_readyz_answers_503_problem_when_database_is_down(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path,
        database_url="postgresql+psycopg://nobody:nothing@127.0.0.1:1/none",
        readiness_timeout_s=1,
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    assert response.headers["content-type"].startswith(MEDIA_TYPE)
    body = response.json()
    assert body["status"] == 503
    assert body["type"].endswith("/not-ready")
    assert "database" in body["detail"]
    checks = {check["name"]: check for check in body["checks"]}
    assert checks["database"]["ok"] is False
    assert checks["database"]["detail"]
    assert checks["storage"]["ok"] is True
    assert body["request_id"] == response.headers["x-request-id"]


def test_readyz_fails_when_storage_directory_cannot_be_written(tmp_path: Path) -> None:
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("a file where the storage directory should be")
    settings = make_settings(tmp_path, storage_dir=blocker / "objects")
    with TestClient(create_app(settings)) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    checks = {check["name"]: check["ok"] for check in response.json()["checks"]}
    assert checks == {"database": True, "storage": False}


def test_readyz_fails_fast_when_object_store_is_unreachable(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path,
        storage_backend="s3",
        s3_endpoint_url="http://127.0.0.1:1",
        readiness_timeout_s=1,
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    checks = {check["name"]: check for check in response.json()["checks"]}
    assert checks["storage"]["ok"] is False
    assert checks["storage"]["duration_ms"] < 5_000
