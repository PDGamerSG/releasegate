"""The evidence graph as plain data: typed nodes and edges with flat properties.

Projection builds a :class:`Graph` without a database, so it can be tested, exported as
a snapshot for the web app, and written to Neo4j by :mod:`releasegate_graph.store`.
Property values are scalars or lists of strings only, which is what Neo4j can store.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

type Scalar = str | int | float | bool
type PropValue = Scalar | list[str] | None
type Props = dict[str, PropValue]


class NodeLabel(StrEnum):
    """Node labels. Every node also carries ``Entity``, which holds the unique ``id``."""

    PROJECT = "Project"
    PACKAGE = "Package"
    DOCUMENT = "Document"
    PURCHASE_ORDER = "PurchaseOrder"
    VENDOR = "Vendor"
    PERSON = "Person"


class EdgeType(StrEnum):
    HAS_PACKAGE = "HAS_PACKAGE"
    """Project to package."""
    FILED_UNDER = "FILED_UNDER"
    """Document to the package or project folder it was filed in."""
    REVISION_OF = "REVISION_OF"
    """PO document to the purchase order it is a revision of."""
    SUPERSEDES = "SUPERSEDES"
    """Later PO revision document to the one it replaces."""
    SUPPLIED_BY = "SUPPLIED_BY"
    """Purchase order to the vendor named on it."""
    ORDERED_FOR = "ORDERED_FOR"
    """Purchase order to the package it orders."""
    SENT = "SENT"
    """Person to an email they sent."""
    SENT_TO = "SENT_TO"
    """Email to a recipient; ``cc`` is true for copies."""
    REPLIES_TO = "REPLIES_TO"
    """Email to the message it answers."""
    ATTACHES = "ATTACHES"
    """Email to a document of the corpus attached to it."""


class GraphNode(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: Annotated[str, Field(min_length=1)]
    label: NodeLabel
    name: Annotated[str, Field(min_length=1)]
    """What the interface prints for the node."""
    props: Props = Field(default_factory=dict[str, PropValue])


class GraphEdge(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source: Annotated[str, Field(min_length=1)]
    target: Annotated[str, Field(min_length=1)]
    type: EdgeType
    props: Props = Field(default_factory=dict[str, PropValue])

    @property
    def key(self) -> tuple[str, EdgeType, str]:
        return (self.source, self.type, self.target)


class Graph(BaseModel):
    """Nodes and edges, each edge between two nodes of the graph."""

    model_config = ConfigDict(extra="forbid")

    nodes: list[GraphNode] = Field(default_factory=list[GraphNode])
    edges: list[GraphEdge] = Field(default_factory=list[GraphEdge])

    def node(self, node_id: str) -> GraphNode | None:
        return next((n for n in self.nodes if n.id == node_id), None)

    def of_label(self, label: NodeLabel) -> list[GraphNode]:
        return [n for n in self.nodes if n.label is label]

    def of_type(self, edge_type: EdgeType) -> list[GraphEdge]:
        return [e for e in self.edges if e.type is edge_type]


def _known(props: dict[str, PropValue]) -> Props:
    """Properties without ``None``: an unknown value is absent, as Neo4j stores it."""
    return {key: value for key, value in props.items() if value is not None}


class GraphBuilder:
    """Collects nodes and edges once each. A node added twice keeps its first name and
    merges properties, later values filling only the gaps. ``None`` values are dropped."""

    def __init__(self) -> None:
        self._nodes: dict[str, GraphNode] = {}
        self._edges: dict[tuple[str, EdgeType, str], GraphEdge] = {}

    def node(self, node_id: str, label: NodeLabel, name: str, **props: PropValue) -> str:
        current = self._nodes.get(node_id)
        if current is None:
            self._nodes[node_id] = GraphNode(
                id=node_id, label=label, name=name, props=_known(props)
            )
        else:
            if current.label is not label:
                raise ValueError(f"{node_id} is a {current.label}, not a {label}")
            merged = {**_known(props), **current.props}
            self._nodes[node_id] = current.model_copy(update={"props": merged})
        return node_id

    def edge(self, source: str, edge_type: EdgeType, target: str, **props: PropValue) -> None:
        key = (source, edge_type, target)
        if key not in self._edges:
            self._edges[key] = GraphEdge(
                source=source, target=target, type=edge_type, props=_known(props)
            )

    def has_node(self, node_id: str) -> bool:
        return node_id in self._nodes

    def build(self) -> Graph:
        missing = {
            end
            for edge in self._edges.values()
            for end in (edge.source, edge.target)
            if end not in self._nodes
        }
        if missing:
            raise ValueError(f"edges point at unknown nodes: {sorted(missing)[:5]}")
        nodes = sorted(self._nodes.values(), key=lambda n: (n.label.value, n.id))
        edges = sorted(self._edges.values(), key=lambda e: (e.type.value, e.source, e.target))
        return Graph(nodes=nodes, edges=edges)


def revision_order(revision: str) -> tuple[int, int, str]:
    """Sort key for normalized revision labels: numbers before letters, each in natural
    order, so 0, 1, 2, then A, B."""
    return (0, int(revision), "") if revision.isdigit() else (1, 0, revision)


def merge(*graphs: Graph) -> Graph:
    """One graph from several. Shared nodes (a vendor, a person) appear once."""
    builder = GraphBuilder()
    for graph in graphs:
        for node in graph.nodes:
            builder.node(node.id, node.label, node.name, **node.props)
        for edge in graph.edges:
            builder.edge(edge.source, edge.type, edge.target, **edge.props)
    return builder.build()


__all__ = [
    "EdgeType",
    "Graph",
    "GraphBuilder",
    "GraphEdge",
    "GraphNode",
    "NodeLabel",
    "PropValue",
    "Props",
    "merge",
    "revision_order",
]
