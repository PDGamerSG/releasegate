"""Every response carries a request id; unsafe incoming ids are replaced."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from releasegate_api.request_id import accept_request_id
from releasegate_core.ids import IdPrefix, parse_id


def test_a_new_request_id_is_minted(client: TestClient) -> None:
    response = client.get("/healthz")
    prefix, _ = parse_id(response.headers["x-request-id"], IdPrefix.REQUEST)
    assert prefix is IdPrefix.REQUEST


def test_each_request_gets_its_own_id(client: TestClient) -> None:
    first = client.get("/healthz").headers["x-request-id"]
    second = client.get("/healthz").headers["x-request-id"]
    assert first != second


def test_a_safe_caller_id_is_echoed(client: TestClient) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "gateway-42.a:b"})
    assert response.headers["x-request-id"] == "gateway-42.a:b"


@pytest.mark.parametrize(
    "unsafe",
    ["", "has space", "line\\nbreak", "x" * 129, 'quote"', "{json}"],
)
def test_an_unsafe_caller_id_is_replaced(unsafe: str) -> None:
    accepted = accept_request_id(unsafe)
    assert accepted != unsafe
    assert accepted.startswith("req_")


def test_cors_preflight_has_an_id_and_exposes_it(client: TestClient) -> None:
    response = client.options(
        "/healthz",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["x-request-id"].startswith("req_")
    simple = client.get("/healthz", headers={"Origin": "http://localhost:3000"})
    assert "x-request-id" in simple.headers["access-control-expose-headers"].lower()
