"""The streamable HTTP transport: the token gate, the health route and the bind rule."""

from __future__ import annotations

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from releasegate_mcp.__main__ import http_app
from releasegate_mcp.auth import BearerTokenGate

from .conftest import make_settings


def _echo(request: Request) -> PlainTextResponse:
    return PlainTextResponse("inside")


INNER = Starlette(routes=[Route("/mcp", _echo, methods=["POST"]), Route("/healthz", _echo)])


def test_requests_without_the_token_are_refused() -> None:
    client = TestClient(BearerTokenGate(INNER, "s3cret"))
    response = client.post("/mcp")
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")
    assert client.post("/mcp", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_requests_with_the_token_pass() -> None:
    client = TestClient(BearerTokenGate(INNER, "s3cret"))
    response = client.post("/mcp", headers={"Authorization": "Bearer s3cret"})
    assert response.status_code == 200
    assert response.text == "inside"


def test_health_needs_no_token() -> None:
    client = TestClient(BearerTokenGate(INNER, "s3cret"))
    assert client.get("/healthz").status_code == 200


def test_an_empty_token_is_not_accepted_as_a_gate() -> None:
    with pytest.raises(ValueError, match="empty token"):
        BearerTokenGate(INNER, "")


def test_blank_token_setting_means_no_token() -> None:
    assert make_settings(mcp_token="  ").mcp_token is None


def test_serving_off_localhost_without_a_token_is_refused() -> None:
    with pytest.raises(SystemExit, match="RG_MCP_TOKEN"):
        http_app(make_settings(mcp_host="0.0.0.0"))


def test_served_app_answers_health_and_gates_mcp() -> None:
    app = http_app(make_settings(mcp_host="0.0.0.0", mcp_token="s3cret"))
    with TestClient(app, base_url="http://mcp.test") as client:
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert client.post("/mcp", json={}).status_code == 401
