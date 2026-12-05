from __future__ import annotations

from releasegate_graph.insights import people_activity, stats, subgraph, vendor_exposure
from releasegate_graph.model import Graph, NodeLabel
from releasegate_graph.project import package_id, project_id, vendor_id


def test_stats_count_every_label_and_type(alpha: Graph) -> None:
    counted = stats(alpha)
    assert sum(counted.nodes.values()) == len(alpha.nodes)
    assert sum(counted.edges.values()) == len(alpha.edges)
    assert counted.nodes["Package"] == 6


def test_vendor_exposure_counts_orders_and_revision_documents(alpha: Graph) -> None:
    rows = {r.vendor_id: r for r in vendor_exposure(alpha)}
    thornbury = rows[vendor_id("Thornbury Cross Energy Apparatus")]
    assert thornbury.projects == ["ALPHA"]
    assert thornbury.packages == ["ALPHA/SWGR-A", "ALPHA/SWGR-B"]
    assert thornbury.orders == 2
    assert thornbury.revisions == 5


def test_vendors_are_shared_across_projects(alpha_beta: Graph) -> None:
    rows = vendor_exposure(alpha_beta)
    assert len({r.vendor_id for r in rows}) == len(rows)
    assert sum(r.orders for r in rows) == len(alpha_beta.of_label(NodeLabel.PURCHASE_ORDER))


def test_people_activity_is_sorted_busiest_first(alpha: Graph) -> None:
    rows = people_activity(alpha)
    totals = [r.sent + r.received for r in rows]
    assert totals == sorted(totals, reverse=True)
    assert all(r.projects == ["ALPHA"] for r in rows)


def test_package_subgraph_keeps_its_records_and_linked_vendor(alpha: Graph) -> None:
    part = subgraph(alpha, "ALPHA", "SWGR-A")
    ids = {n.id for n in part.nodes}
    assert project_id("ALPHA") in ids
    assert package_id("ALPHA", "SWGR-A") in ids
    assert vendor_id("Thornbury Cross Energy Apparatus") in ids
    assert package_id("ALPHA", "GEN-1") not in ids
    docs = part.of_label(NodeLabel.DOCUMENT)
    assert docs
    assert all(d.props["package"] == "SWGR-A" for d in docs)
    assert all(e.source in ids and e.target in ids for e in part.edges)


def test_project_subgraph_of_a_merged_graph_is_that_project(
    alpha_beta: Graph, alpha: Graph
) -> None:
    part = subgraph(alpha_beta, "ALPHA")
    assert {n.id for n in part.nodes} == {n.id for n in alpha.nodes}
    assert {e.key for e in part.edges} == {e.key for e in alpha.edges}
