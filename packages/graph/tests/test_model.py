from __future__ import annotations

import pytest

from releasegate_graph.model import EdgeType, GraphBuilder, NodeLabel, merge, revision_order


def test_builder_keeps_each_node_and_edge_once_and_fills_gaps() -> None:
    b = GraphBuilder()
    b.node("vendor:a", NodeLabel.VENDOR, "A", country=None)
    b.node("vendor:a", NodeLabel.VENDOR, "A again", country="IN", city="Pune", region=None)
    b.node("po:X/1", NodeLabel.PURCHASE_ORDER, "1")
    b.edge("po:X/1", EdgeType.SUPPLIED_BY, "vendor:a", quote="A")
    b.edge("po:X/1", EdgeType.SUPPLIED_BY, "vendor:a", quote="other")
    graph = b.build()
    vendor = graph.node("vendor:a")
    assert vendor is not None
    assert vendor.name == "A"
    assert vendor.props == {"country": "IN", "city": "Pune"}
    assert len(graph.edges) == 1
    assert graph.edges[0].props == {"quote": "A"}


def test_builder_refuses_a_label_change() -> None:
    b = GraphBuilder()
    b.node("x", NodeLabel.VENDOR, "X")
    with pytest.raises(ValueError, match="is a Vendor"):
        b.node("x", NodeLabel.PERSON, "X")


def test_builder_refuses_edges_to_unknown_nodes() -> None:
    b = GraphBuilder()
    b.node("a", NodeLabel.PERSON, "a")
    b.edge("a", EdgeType.SENT, "doc:missing")
    with pytest.raises(ValueError, match="unknown nodes"):
        b.build()


def test_merge_shares_nodes_between_graphs() -> None:
    one = GraphBuilder()
    one.node("vendor:a", NodeLabel.VENDOR, "A")
    one.node("po:X/1", NodeLabel.PURCHASE_ORDER, "1", project="X")
    one.edge("po:X/1", EdgeType.SUPPLIED_BY, "vendor:a")
    two = GraphBuilder()
    two.node("vendor:a", NodeLabel.VENDOR, "A")
    two.node("po:Y/9", NodeLabel.PURCHASE_ORDER, "9", project="Y")
    two.edge("po:Y/9", EdgeType.SUPPLIED_BY, "vendor:a")
    graph = merge(one.build(), two.build())
    assert len(graph.of_label(NodeLabel.VENDOR)) == 1
    assert len(graph.of_type(EdgeType.SUPPLIED_BY)) == 2


def test_revision_order_puts_numbers_before_letters() -> None:
    labels = ["B", "10", "A", "2", "0"]
    assert sorted(labels, key=revision_order) == ["0", "2", "10", "A", "B"]
