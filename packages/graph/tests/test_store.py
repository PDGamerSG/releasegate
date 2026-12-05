"""The Neo4j store gives the same answers as the in-memory functions."""

from __future__ import annotations

from releasegate_graph.insights import (
    people_activity,
    stats,
    subgraph,
    vendor_exposure,
    vendor_scorecard,
)
from releasegate_graph.model import Graph, NodeLabel
from releasegate_graph.project import package_id, po_id
from releasegate_graph.store import GraphStore


def same(a: Graph, b: Graph) -> None:
    assert {(n.id, n.label, n.name) for n in a.nodes} == {(n.id, n.label, n.name) for n in b.nodes}
    assert {n.id: n.props for n in a.nodes} == {n.id: n.props for n in b.nodes}
    assert {e.key for e in a.edges} == {e.key for e in b.edges}


def test_write_and_read_back_match_memory(store: GraphStore, alpha_beta: Graph) -> None:
    summary = store.write(alpha_beta)
    assert summary.nodes == len(alpha_beta.nodes)
    assert store.stats() == stats(alpha_beta)
    assert store.projects() == ["ALPHA", "BETA"]
    same(store.subgraph("ALPHA"), subgraph(alpha_beta, "ALPHA"))
    same(store.subgraph("ALPHA", "SWGR-A"), subgraph(alpha_beta, "ALPHA", "SWGR-A"))
    assert store.vendors() == vendor_exposure(alpha_beta)
    assert store.vendor_scorecard() == vendor_scorecard(alpha_beta)
    assert store.people() == people_activity(alpha_beta)


def test_rewrite_prunes_what_is_gone(store: GraphStore, alpha_beta: Graph, alpha: Graph) -> None:
    store.write(alpha_beta)
    summary = store.write(alpha)
    assert summary.pruned_nodes > 0
    assert store.projects() == ["ALPHA"]
    assert store.stats() == stats(alpha)


def test_neighborhood_and_search(store: GraphStore, alpha: Graph) -> None:
    store.write(alpha)
    near = store.neighborhood(po_id("ALPHA", "PO-ALPHA-1001"))
    labels = {n.label for n in near.nodes}
    assert {
        NodeLabel.PURCHASE_ORDER,
        NodeLabel.DOCUMENT,
        NodeLabel.VENDOR,
        NodeLabel.PACKAGE,
    } <= labels
    two = store.neighborhood(package_id("ALPHA", "SWGR-A"), depth=2)
    assert len(two.nodes) > len(store.neighborhood(package_id("ALPHA", "SWGR-A")).nodes)
    found = store.search("thornbury")
    assert [n.label for n in found] == [NodeLabel.VENDOR]
    assert store.neighborhood("missing").nodes == []
