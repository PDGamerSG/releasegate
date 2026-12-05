"""Questions asked of the graph, answered over a :class:`Graph` in memory.

:mod:`releasegate_graph.store` answers the same questions in Cypher against Neo4j. The
integration tests check that both give the same answer on the same graph, and the web
snapshot is built from these functions when no database is configured.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from releasegate_graph.model import (
    EdgeType,
    Graph,
    GraphBuilder,
    GraphNode,
    NodeLabel,
    revision_order,
)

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


class SignalKey(StrEnum):
    """What the vendor scorecard counts. Each is a fact printed on a document."""

    PO_REISSUE = "po_reissue"
    """A purchase order revision on file after the order's first revision on file."""
    PO_HOLD = "po_hold"
    """A purchase order revision that prints the status *on hold*."""
    PO_CANCELLED = "po_cancelled"
    """A purchase order revision that prints the status *cancelled*."""
    PO_UNSIGNED = "po_unsigned"
    """A purchase order revision whose signature block was read as not executed."""
    REVIEW_COMMENTS = "review_comments"
    """A review comment document filed under a package ordered only from this vendor."""
    SUBMITTAL = "submittal"
    """A submittal document filed under a package ordered only from this vendor."""


class CitedDocument(_Row):
    """A document a signal rests on, with what is needed to open and check it."""

    doc_id: str
    file: str
    sha256: str | None = None
    project: str | None = None
    package: str | None = None
    doc_type: str | None = None
    po_number: str | None = None
    revision: str | None = None
    revision_date: str | None = None
    quote: str | None = None
    """The verbatim text the signal was read from, when the reader kept it."""


class VendorSignal(_Row):
    key: SignalKey
    count: int
    documents: list[CitedDocument]

    @model_validator(mode="after")
    def _count_is_the_documents(self) -> Self:
        if self.count != len(self.documents):
            raise ValueError(f"{self.key}: count {self.count} but {len(self.documents)} documents")
        return self


class VendorScorecard(_Row):
    """A supplier's delivery-risk signals: counts of documents, each one cited.

    There is no score, weight or prediction. A count of zero means that no such document
    is on file, not that the vendor carries no risk.
    """

    vendor_id: str
    name: str
    projects: list[str]
    packages: list[str]
    """``PROJECT/TAG`` of each package ordered from the vendor."""
    shared_packages: list[str]
    """Packages that also have an order from another vendor, or from a supplier that could
    not be read. Their review comments and submittals are counted for no vendor."""
    orders: int
    signals: list[VendorSignal]
    """One entry per :class:`SignalKey`, in that order."""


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


_PO_STATUS_SIGNALS = {"on_hold": SignalKey.PO_HOLD, "cancelled": SignalKey.PO_CANCELLED}
_PACKAGE_SIGNALS = {
    "review_comments": SignalKey.REVIEW_COMMENTS,
    "submittal": SignalKey.SUBMITTAL,
}
SCORECARD_DOC_TYPES = tuple(sorted(_PACKAGE_SIGNALS))
"""Types of package document the scorecard counts."""


def _cited(doc: GraphNode, quote: str | None, revision: str | None = None) -> CitedDocument:
    return CitedDocument(
        doc_id=doc.id,
        file=_text(doc, "file") or doc.name,
        sha256=_text(doc, "sha256"),
        project=_text(doc, "project"),
        package=_text(doc, "package"),
        doc_type=_text(doc, "doc_type"),
        po_number=_text(doc, "po_number"),
        revision=revision or _text(doc, "revision"),
        revision_date=_text(doc, "revision_date"),
        quote=quote,
    )


def _package_name(node: GraphNode) -> str:
    return f"{_text(node, 'project')}/{_text(node, 'package') or node.name}"


def _order_signals(
    nodes: dict[str, GraphNode], revisions: list[tuple[str, str]]
) -> dict[SignalKey, list[CitedDocument]]:
    """Signals printed on one order's revision documents, given as (document, revision)
    pairs from the ``REVISION_OF`` links.

    Copies of one revision count once; the copy with the first file name is cited.
    """
    by_revision: dict[str, GraphNode] = {}
    for doc_id, revision in sorted(revisions, key=lambda r: (nodes[r[0]].name, r[0])):
        by_revision.setdefault(revision, nodes[doc_id])
    found: dict[SignalKey, list[CitedDocument]] = defaultdict(list[CitedDocument])
    ordered = sorted(by_revision, key=revision_order)
    for revision in ordered[1:]:
        doc = by_revision[revision]
        found[SignalKey.PO_REISSUE].append(_cited(doc, _text(doc, "revision_quote"), revision))
    for revision in ordered:
        doc = by_revision[revision]
        status = _PO_STATUS_SIGNALS.get(_text(doc, "po_status") or "")
        if status is not None:
            found[status].append(_cited(doc, _text(doc, "status_quote"), revision))
        if doc.props.get("executed") is False:
            found[SignalKey.PO_UNSIGNED].append(_cited(doc, _text(doc, "executed_quote"), revision))
    return found


def vendor_scorecard(graph: Graph) -> list[VendorScorecard]:
    """Each vendor's delivery-risk signals, most orders first.

    Read only from what the projection put on the graph: the purchase order revisions
    linked to the vendor's orders, and the documents filed under packages that only this
    vendor supplies. Nothing is weighted or predicted.
    """
    nodes = {n.id: n for n in graph.nodes}
    vendors_of_order: dict[str, set[str]] = defaultdict(set)
    for edge in graph.of_type(EdgeType.SUPPLIED_BY):
        vendors_of_order[edge.source].add(edge.target)
    revisions_of_order: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for edge in graph.of_type(EdgeType.REVISION_OF):
        revision = edge.props.get("revision")
        if isinstance(revision, str):
            revisions_of_order[edge.target].append((edge.source, revision))
    packages_of_order: dict[str, set[str]] = defaultdict(set)
    vendors_of_package: dict[str, set[str | None]] = defaultdict(set)
    for edge in graph.of_type(EdgeType.ORDERED_FOR):
        packages_of_order[edge.source].add(edge.target)
        vendors_of_package[edge.target] |= vendors_of_order.get(edge.source) or {None}
    docs_of_package: dict[str, set[str]] = defaultdict(set)
    for edge in graph.of_type(EdgeType.FILED_UNDER):
        if nodes[edge.target].label is NodeLabel.PACKAGE:
            docs_of_package[edge.target].add(edge.source)

    orders_of_vendor: dict[str, set[str]] = defaultdict(set)
    for order, vendors in vendors_of_order.items():
        for vid in vendors:
            orders_of_vendor[vid].add(order)

    rows: list[VendorScorecard] = []
    for vid, order_ids in orders_of_vendor.items():
        found: dict[SignalKey, list[CitedDocument]] = defaultdict(list[CitedDocument])
        for order in sorted(order_ids):
            for key, docs in _order_signals(nodes, revisions_of_order[order]).items():
                found[key].extend(docs)
        package_ids = {p for o in order_ids for p in packages_of_order[o]}
        own = sorted(p for p in package_ids if vendors_of_package[p] == {vid})
        for package in own:
            for doc_id in sorted(docs_of_package[package], key=lambda d: (nodes[d].name, d)):
                doc = nodes[doc_id]
                key = _PACKAGE_SIGNALS.get(_text(doc, "doc_type") or "")
                if key is not None:
                    found[key].append(_cited(doc, None))
        orders = [nodes[o] for o in order_ids]
        rows.append(
            VendorScorecard(
                vendor_id=vid,
                name=nodes[vid].name,
                projects=sorted({p for o in orders if (p := _text(o, "project"))}),
                packages=sorted(_package_name(nodes[p]) for p in package_ids),
                shared_packages=sorted(
                    _package_name(nodes[p]) for p in package_ids if p not in own
                ),
                orders=len(order_ids),
                signals=[
                    VendorSignal(key=key, count=len(found[key]), documents=found[key])
                    for key in SignalKey
                ],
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
    "SCORECARD_DOC_TYPES",
    "SHARED_LABELS",
    "CitedDocument",
    "GraphStats",
    "PersonActivity",
    "SignalKey",
    "VendorExposure",
    "VendorScorecard",
    "VendorSignal",
    "people_activity",
    "stats",
    "subgraph",
    "vendor_exposure",
    "vendor_scorecard",
]
