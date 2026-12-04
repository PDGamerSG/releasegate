"""The committed OpenAPI document matches the app, and /docs serves it."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from releasegate_api.openapi import DOCUMENT, openapi_document, render


def test_committed_document_is_current() -> None:
    assert DOCUMENT.exists(), "run python -m releasegate_api.openapi"
    assert DOCUMENT.read_text(encoding="utf-8") == render(openapi_document()), (
        "apps/api/openapi.json is stale; run python -m releasegate_api.openapi"
    )


def test_document_describes_probes_and_problem_shape() -> None:
    document = json.loads(DOCUMENT.read_text(encoding="utf-8"))
    assert {"/healthz", "/readyz"} <= document["paths"].keys()
    assert "Problem" in document["components"]["schemas"]
    ready = document["paths"]["/readyz"]["get"]["responses"]
    assert "application/problem+json" in ready["503"]["content"]


def test_docs_and_schema_are_served(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    served = client.get("/openapi.json").json()
    assert served["info"]["title"] == "ReleaseGate API"
