"""The /v1/graph routes: 503 without a database, and live answers from Neo4j."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from releasegate_api.app import create_app
from releasegate_graph.project import project_folder
from releasegate_graph.store import GraphStore

from .conftest import make_settings

SYNTHETIC = Path(__file__).resolve().parents[3] / "data" / "synthetic"
NEO4J = os.environ.get("RG_TEST_NEO4J_URI")
PASSWORD = os.environ.get("RG_TEST_NEO4J_PASSWORD", "releasegate-dev-only")


def test_graph_routes_answer_503_without_a_database(client: TestClient) -> None:
    response = client.get("/v1/graph/stats")
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"].endswith("/graph-unavailable")


def test_vendor_scorecard_answers_503_without_a_database(client: TestClient) -> None:
    response = client.get("/v1/graph/vendors/scorecard")
    assert response.status_code == 503
    assert response.json()["type"].endswith("/graph-unavailable")


def test_graph_routes_answer_503_when_the_database_is_down(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, neo4j_uri="bolt://127.0.0.1:9", neo4j_password="x")
    with TestClient(create_app(settings)) as client:
        response = client.get("/v1/graph/projects")
    assert response.status_code == 503


@pytest.fixture
def live(tmp_path: Path) -> Iterator[TestClient]:
    if not NEO4J:
        pytest.skip("set RG_TEST_NEO4J_URI to run Neo4j tests")
    settings = make_settings(tmp_path, neo4j_uri=NEO4J, neo4j_password=PASSWORD)
    app = create_app(settings)
    store = app.state.resources.graph
    assert isinstance(store, GraphStore)
    store.wait(60)
    store.clear()
    store.ensure_schema()
    store.write(project_folder(SYNTHETIC / "ALPHA"))
    with TestClient(app) as client:
        yield client
        store.clear()


def test_project_graph_and_package_filter(live: TestClient) -> None:
    whole = live.get("/v1/graph/projects/alpha").json()
    part = live.get("/v1/graph/projects/ALPHA", params={"package": "SWGR-A"}).json()
    assert len(part["nodes"]) < len(whole["nodes"])
    labels = {n["label"] for n in part["nodes"]}
    assert {"Project", "Package", "Document", "PurchaseOrder", "Vendor"} <= labels
    assert live.get("/v1/graph/projects").json() == ["ALPHA"]


def test_neighborhood_search_vendors_people(live: TestClient) -> None:
    near = live.get("/v1/graph/neighborhood", params={"node": "po:ALPHA/PO-ALPHA-1001"})
    assert near.status_code == 200
    assert any(n["label"] == "Vendor" for n in near.json()["nodes"])
    assert live.get("/v1/graph/neighborhood", params={"node": "po:NOPE/1"}).status_code == 404
    found = live.get("/v1/graph/search", params={"q": "thornbury"}).json()
    assert [n["label"] for n in found] == ["Vendor"]
    vendors = live.get("/v1/graph/vendors").json()
    assert any(v["name"] == "Thornbury Cross Energy Apparatus" for v in vendors)
    assert live.get("/v1/graph/people").json()
    assert live.get("/v1/graph/stats").json()["nodes"]["Project"] == 1


def test_vendor_scorecard_cites_each_counted_document(live: TestClient) -> None:
    response = live.get("/v1/graph/vendors/scorecard")
    assert response.status_code == 200
    cards = {c["name"]: c for c in response.json()}
    signals = {s["key"]: s for s in cards["Thornbury Cross Energy Apparatus"]["signals"]}
    reissues = signals["po_reissue"]
    assert reissues["count"] == 3
    assert [d["file"] for d in reissues["documents"]] == [
        "PO-ALPHA-1001_rev1.pdf",
        "PO-ALPHA-1001_rev2.pdf",
        "PO-ALPHA-1001_rev3.pdf",
    ]
    assert all(d["sha256"] and d["quote"] for d in reissues["documents"])
    assert signals["po_hold"] == {"key": "po_hold", "count": 0, "documents": []}
