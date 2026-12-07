"""Errors are RFC 9457 problem details with the request id."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel

from releasegate_api.app import create_app
from releasegate_api.problems import MEDIA_TYPE, ProblemError

from .conftest import make_settings

_SENTINEL = "SYNTHETIC_PRIVATE_DOCUMENT_SENTINEL"


def _app_with_routes(tmp_path: Path) -> FastAPI:
    app = create_app(make_settings(tmp_path))

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret detail that must not leak")

    @app.get("/conflict")
    async def conflict() -> None:
        raise ProblemError(409, "verdict-stale", "The verdict was computed on older facts.")

    @app.get("/count")
    async def count(n: int = Query(ge=1)) -> dict[str, int]:
        return {"n": n}

    return app


def test_unknown_route_is_a_404_problem(client: TestClient) -> None:
    response = client.get("/v1/nothing-here", headers={"X-Request-ID": "trace-1"})
    assert response.status_code == 404
    assert response.headers["content-type"].startswith(MEDIA_TYPE)
    body = response.json()
    assert body["type"].endswith("/not-found")
    assert body["title"] == "Not Found"
    assert body["status"] == 404
    assert body["instance"] == "/v1/nothing-here"
    assert body["request_id"] == "trace-1"


def test_wrong_method_is_a_405_problem_with_allow_header(client: TestClient) -> None:
    response = client.post("/healthz")
    assert response.status_code == 405
    assert response.headers["allow"] == "GET"
    assert response.json()["type"].endswith("/method-not-allowed")


def test_invalid_input_lists_each_field(tmp_path: Path) -> None:
    with TestClient(_app_with_routes(tmp_path)) as client:
        response = client.get("/count", params={"n": "0"})
    assert response.status_code == 422
    body = response.json()
    assert body["type"].endswith("/validation-error")
    assert body["errors"][0]["location"] == ["query", "n"]
    assert body["errors"][0]["code"] == "greater_than_equal"


def test_a_raised_problem_keeps_its_type(tmp_path: Path) -> None:
    with TestClient(_app_with_routes(tmp_path)) as client:
        response = client.get("/conflict")
    assert response.status_code == 409
    body = response.json()
    assert body["type"].endswith("/verdict-stale")
    assert body["detail"] == "The verdict was computed on older facts."


def test_an_unexpected_error_is_a_500_problem_that_leaks_nothing(tmp_path: Path) -> None:
    app = _app_with_routes(tmp_path)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom", headers={"X-Request-ID": "trace-500"})
    assert response.status_code == 500
    assert response.headers["content-type"].startswith(MEDIA_TYPE)
    assert response.headers["x-request-id"] == "trace-500"
    body = response.json()
    assert body["type"].endswith("/internal-error")
    assert body["request_id"] == "trace-500"
    assert "secret" not in response.text


@pytest.mark.parametrize("raise_server_exceptions", [False, True])
def test_internal_validation_does_not_log_document_input(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, raise_server_exceptions: bool
) -> None:
    app = _app_with_routes(tmp_path)

    class Row(BaseModel):
        integer: int

    @app.get("/test-only-log-probe/{record_id}")
    def force_validation_failure(record_id: str) -> None:
        try:
            raise ValueError(f"{_SENTINEL} in {record_id}")
        except ValueError:
            Row.model_validate({"integer": _SENTINEL})

    with TestClient(app, raise_server_exceptions=raise_server_exceptions) as client:
        response = client.get(
            "/test-only-log-probe/synthetic-row", headers={"X-Request-ID": "trace-private"}
        )
    assert response.status_code == 500
    assert _SENTINEL not in response.text
    (record,) = [r for r in caplog.records if r.name == "releasegate_api.problems"]
    assert _SENTINEL not in caplog.text
    assert record.exc_info is None
    # The logger's ``extra`` fields live in the record's __dict__.
    fields = vars(record)
    assert fields["request_id"] == "trace-private"
    assert fields["route"] == "/test-only-log-probe/{record_id}"
    assert fields["exception_class"] == "ValidationError"
