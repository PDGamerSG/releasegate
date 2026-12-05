"""Questions asked of the graph, answered over a :class:`Graph` in memory.

:mod:`releasegate_graph.store` answers the same questions in Cypher against Neo4j. The
integration tests check that both give the same answer on the same graph, and the web
snapshot is built from these functions when no database is configured.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from pydantic import BaseModel, ConfigDict

from releasegate_graph.model import EdgeType, Graph, GraphBuilder, GraphNode, NodeLabel

INTERNAL_PROPS = frozenset({"id", "name", "label", "origin", "sync"})
"""Keys the store keeps on every node for itself; never part of ``props``."""


class _Row(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class VendorExposure(_Row):
    """A supplier and every order that names it, across projects."""

    vendor_id: str
    name: str
    projects: list[str]
    packages: list[str]
    """``PROJECT/TAG`` of each package ordered from the vendor."""
    orders: int
    revisions: int
    """PO revision documents read for those orders."""


class PersonActivity(_Row):
    """Someone who sent or received project email."""

    person_id: str
    name: str
    address: str
    domain: str | None
    sent: int
    received: int
    projects: list[str]
    packages: list[str]


class GraphStats(_Row):
    nodes: dict[str, int]
    edges: dict[str, int]


def _text(node: GraphNode, key: str) -> str | None:
    value = node.props.get(key)
    return value if isinstance(value, str) else None


def stats(graph: Graph) -> GraphStats:
    return GraphStats(
        nodes=dict(sorted(Counter(n.label.value for n in graph.nodes).items())),
        edges=dict(sorted(Counter(e.type.value for e in graph.edges).items())),
    )


def vendor_exposure(graph: Graph) -> list[VendorExposure]:
    """Vendors with their orders, most orders first."""
    nodes = {n.id: n for n in graph.nodes}
    orders: dict[str, set[str]] = defaultdict(set)
    for edge in graph.of_type(EdgeType.SUPPLIED_BY):
        orders[edge.target].add(edge.source)
    revisions = Counter(e.target for e in graph.of_type(EdgeType.REVISION_OF))
    rows: list[VendorExposure] = []
    for vid, order_ids in orders.items():
        found = [nodes[o] for o in order_ids]
        rows.append(
            VendorExposure(
                vendor_id=vid,
                name=nodes[vid].name,
                projects=sorted({p for o in found if (p := _text(o, "project"))}),
                packages=sorted(
                    {f"{_text(o, 'project')}/{pkg}" for o in found if (pkg := _text(o, "package"))}
                ),
                orders=len(order_ids),
                revisions=sum(revisions[o] for o in order_ids),
            )
        )
    return sorted(rows, key=lambda r: (-r.orders, r.name))


def people_activity(graph: Graph) -> list[PersonActivity]:
    """People on project email, busiest first."""
    nodes = {n.id: n for n in graph.nodes}
    sent: dict[str, set[str]] = defaultdict(set)
    received: dict[str, set[str]] = defaultdict(set)
    for edge in graph.of_type(EdgeType.SENT):
        sent[edge.source].add(edge.target)
    for edge in graph.of_type(EdgeType.SENT_TO):
        received[edge.target].add(edge.source)
    rows: list[PersonActivity] = []
    for person in graph.of_label(NodeLabel.PERSON):
        docs = [nodes[d] for d in sent[person.id] | received[person.id]]
        rows.append(
            PersonActivity(
                person_id=person.id,
                name=person.name,
                address=_text(person, "address") or person.name,
                domain=_text(person, "domain"),
                sent=len(sent[person.id]),
                received=len(received[person.id]),
                projects=sorted({p for d in docs if (p := _text(d, "project"))}),
                packages=sorted(
                    {f"{_text(d, 'project')}/{pkg}" for d in docs if (pkg := _text(d, "package"))}
                ),
            )
        )
    return sorted(rows, key=lambda r: (-(r.sent + r.received), r.address))


SHARED_LABELS = frozenset({NodeLabel.PERSON, NodeLabel.VENDOR})
"""Labels that belong to no single project and join a subgraph through a neighbor."""


def subgraph(graph: Graph, project: str, package: str | None = None) -> Graph:
    """One project, or one package of it, with the people and vendors linked to it."""
    core = {
        n.id
        for n in graph.nodes
        if _text(n, "project") == project
        and (package is None or _text(n, "package") == package or n.label is NodeLabel.PROJECT)
    }
    nodes = {n.id: n for n in graph.nodes}
    keep = set(core)
    for edge in graph.edges:
        for here, there in ((edge.source, edge.target), (edge.target, edge.source)):
            if here in core and nodes[there].label in SHARED_LABELS:
                keep.add(there)
    builder = GraphBuilder()
    for node in graph.nodes:
        if node.id in keep:
            builder.node(node.id, node.label, node.name, **node.props)
    for edge in graph.edges:
        if edge.source in keep and edge.target in keep:
            builder.edge(edge.source, edge.type, edge.target, **edge.props)
    return builder.build()


__all__ = [
    "INTERNAL_PROPS",
    "SHARED_LABELS",
    "GraphStats",
    "PersonActivity",
    "VendorExposure",
    "people_activity",
    "stats",
    "subgraph",
    "vendor_exposure",
]
