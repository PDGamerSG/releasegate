"""The graph tools, over a small graph in memory and over the synthetic folders."""

from __future__ import annotations

from pathlib import Path

import pytest
from mcp.server import MCPServer
from neo4j.exceptions import ServiceUnavailable

from releasegate_graph.model import EdgeType, Graph, GraphBuilder, NodeLabel
from releasegate_mcp.graph_source import FolderGraph, MemoryGraph
from releasegate_mcp.server import build_server

from .conftest import SYNTHETIC, call, error_text, make_settings


def _tiny() -> Graph:
    """Project X with one package, one order of two revisions, a vendor and an email."""
    b = GraphBuilder()
    b.node("project:X", NodeLabel.PROJECT, "X", project="X")
    b.node("package:X/P1", NodeLabel.PACKAGE, "P1", project="X", package="P1")
    b.node("po:X/PO-1", NodeLabel.PURCHASE_ORDER, "PO-1", project="X", package="P1")
    b.node("doc:a", NodeLabel.DOCUMENT, "PO-1_rev0.pdf", project="X", package="P1")
    b.node("doc:b", NodeLabel.DOCUMENT, "PO-1_rev1.pdf", project="X", package="P1")
    b.node("doc:m", NodeLabel.DOCUMENT, "note.eml", project="X", package="P1")
    b.node("vendor:acme", NodeLabel.VENDOR, "Acme Switchgear")
    b.node("person:a@x.test", NodeLabel.PERSON, "A Person", address="a@x.test")
    b.edge("project:X", EdgeType.HAS_PACKAGE, "package:X/P1")
    b.edge("doc:a", EdgeType.REVISION_OF, "po:X/PO-1", revision="0")
    b.edge("doc:b", EdgeType.REVISION_OF, "po:X/PO-1", revision="1")
    b.edge("doc:b", EdgeType.SUPERSEDES, "doc:a", basis="revision_order")
    b.edge("po:X/PO-1", EdgeType.SUPPLIED_BY, "vendor:acme")
    b.edge("po:X/PO-1", EdgeType.ORDERED_FOR, "package:X/P1")
    b.edge("person:a@x.test", EdgeType.SENT, "doc:m")
    b.edge("doc:m", EdgeType.ATTACHES, "doc:b")
    return b.build()


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings(), graph=MemoryGraph(_tiny()))


def _ids(graph: dict[str, object]) -> set[str]:
    nodes = graph["nodes"]
    assert isinstance(nodes, list)
    return {str(n["id"]) for n in nodes}  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]


def test_overview_names_the_source_and_counts(server: MCPServer) -> None:
    out = call(server, "graph_overview").structured_content
    assert out is not None
    assert out["projects"] == ["X"]
    assert out["stats"]["nodes"]["Document"] == 3


def test_neighborhood_one_hop(server: MCPServer) -> None:
    out = call(server, "graph_neighborhood", {"node_id": "po:X/PO-1"}).structured_content
    assert out is not None
    assert _ids(out) == {"po:X/PO-1", "doc:a", "doc:b", "vendor:acme", "package:X/P1"}


def test_neighborhood_two_hops_reaches_the_email(server: MCPServer) -> None:
    out = call(
        server, "graph_neighborhood", {"node_id": "po:X/PO-1", "depth": 2}
    ).structured_content
    assert out is not None
    assert {"doc:m", "project:X"} <= _ids(out)
    assert "person:a@x.test" not in _ids(out)


def test_neighborhood_limit_keeps_the_start_node(server: MCPServer) -> None:
    out = call(
        server, "graph_neighborhood", {"node_id": "po:X/PO-1", "limit": 2}
    ).structured_content
    assert out is not None
    ids = _ids(out)
    assert "po:X/PO-1" in ids
    assert len(ids) == 3


def test_unknown_node_is_an_error(server: MCPServer) -> None:
    text = error_text(call(server, "graph_neighborhood", {"node_id": "po:X/NOPE"}))
    assert "No node 'po:X/NOPE'" in text


def test_search_is_case_blind_and_shortest_first(server: MCPServer) -> None:
    out = call(server, "graph_search", {"text": "po-1"}).structured_content
    assert out is not None
    names = [n["name"] for n in out["result"]]
    assert names == ["PO-1", "PO-1_rev0.pdf", "PO-1_rev1.pdf"]


def test_project_subgraph_and_unknown_project(server: MCPServer) -> None:
    out = call(server, "graph_project", {"project": "x"}).structured_content
    assert out is not None
    assert "vendor:acme" in _ids(out)
    assert "No project 'Y'" in error_text(call(server, "graph_project", {"project": "Y"}))


def test_vendor_exposure_counts_orders(server: MCPServer) -> None:
    out = call(server, "graph_vendors").structured_content
    assert out is not None
    [acme] = out["result"]
    assert acme["name"] == "Acme Switchgear"
    assert acme["orders"] == 1
    assert acme["revisions"] == 2


def test_vendor_scorecard_counts_the_reissue_and_cites_it(server: MCPServer) -> None:
    out = call(server, "graph_vendor_scorecard").structured_content
    assert out is not None
    [acme] = out["result"]
    signals = {s["key"]: s for s in acme["signals"]}
    assert signals["po_reissue"]["count"] == 1
    [reissue] = signals["po_reissue"]["documents"]
    assert reissue["doc_id"] == "doc:b"
    assert signals["po_hold"]["count"] == 0


def test_a_graph_database_that_does_not_answer_is_a_tool_error() -> None:
    class Down(MemoryGraph):
        def vendors(self):  # type: ignore[override]
            raise ServiceUnavailable("down")

    server = build_server(make_settings(), graph=Down(Graph()))
    assert "did not answer" in error_text(call(server, "graph_vendors"))


def test_missing_project_folders_are_a_tool_error(tmp_path: Path) -> None:
    server = build_server(make_settings(), graph=FolderGraph(tmp_path / "missing"))
    assert "not available" in error_text(call(server, "graph_overview"))


def test_without_neo4j_the_synthetic_folders_answer() -> None:
    server = build_server(make_settings(corpus_dir=SYNTHETIC))
    out = call(server, "graph_overview").structured_content
    assert out is not None
    assert out["source"] == "project_folders"
    assert "ALPHA" in out["projects"]
    found = call(server, "graph_search", {"text": "PO-ALPHA-1001"}).structured_content
    assert found is not None
    assert found["result"][0]["id"] == "po:ALPHA/PO-ALPHA-1001"


def test_warm_up_projects_the_folders_once() -> None:
    folders = FolderGraph(SYNTHETIC)
    folders.warm().join(timeout=60)
    first = folders.load()
    assert first is folders.load()
    assert "ALPHA" in first.projects()


def test_failed_warm_up_is_retried_on_use(tmp_path: Path) -> None:
    folders = FolderGraph(tmp_path / "missing")
    folders.warm().join(timeout=5)
    assert "not available" in error_text(
        call(build_server(make_settings(), graph=folders), "graph_people")
    )
