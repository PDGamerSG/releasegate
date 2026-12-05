"""Write the evidence graph to Neo4j and ask it questions in Cypher.

Every node carries the ``Entity`` label with a unique ``id``, plus its own label. Values
always travel as parameters. Labels and relationship types cannot be parameters in
Cypher, so they are formatted into the query text, and only ever from the closed
:class:`NodeLabel` and :class:`EdgeType` enums.
"""

from __future__ import annotations

import time
import uuid
from collections import defaultdict
from typing import Any, LiteralString, cast

from neo4j import Driver, GraphDatabase, RoutingControl
from neo4j.exceptions import ServiceUnavailable
from pydantic import BaseModel, ConfigDict

from releasegate_graph.insights import (
    INTERNAL_PROPS,
    SCORECARD_DOC_TYPES,
    GraphStats,
    PersonActivity,
    VendorExposure,
    VendorScorecard,
    vendor_scorecard,
)
from releasegate_graph.model import EdgeType, Graph, GraphBuilder, GraphNode, NodeLabel, PropValue
from releasegate_graph.settings import GraphSettings

BATCH = 500
CORPUS = "corpus"
"""Origin of nodes and edges projected from document folders."""


class WriteSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    sync: str
    nodes: int
    edges: int
    pruned_nodes: int
    pruned_edges: int


def _query(text: str) -> LiteralString:
    """Mark a query built only from enum values as safe to send."""
    return cast(LiteralString, text)


def _props(raw: dict[str, Any]) -> dict[str, PropValue]:
    out: dict[str, PropValue] = {}
    for key, value in raw.items():
        if key in INTERNAL_PROPS:
            continue
        if isinstance(value, list):
            out[key] = [str(v) for v in cast(list[Any], value)]
        elif value is None or isinstance(value, str | int | float | bool):
            out[key] = value
        else:
            out[key] = str(value)
    return out


def _chunks[T](rows: list[T]) -> list[list[T]]:
    return [rows[i : i + BATCH] for i in range(0, len(rows), BATCH)]


class GraphStore:
    """A Neo4j database holding the evidence graph."""

    def __init__(self, driver: Driver, database: str = "neo4j") -> None:
        self.driver = driver
        self.database = database

    @classmethod
    def from_settings(cls, settings: GraphSettings) -> GraphStore | None:
        url = settings.neo4j_url()
        if url is None:
            return None
        password = settings.neo4j_password.get_secret_value() if settings.neo4j_password else ""
        # The driver types its **config as untyped keyword arguments.
        driver = GraphDatabase.driver(  # pyright: ignore[reportUnknownMemberType]
            url,
            auth=(settings.neo4j_user, password),
            connection_timeout=10,
            max_connection_pool_size=20,
        )
        return cls(driver, settings.neo4j_database)

    def close(self) -> None:
        self.driver.close()

    def wait(self, timeout_s: float = 60.0, interval_s: float = 3.0) -> None:
        """Block until the database answers, or raise after ``timeout_s``."""
        deadline = time.monotonic() + timeout_s
        while True:
            try:
                self.driver.verify_connectivity()  # pyright: ignore[reportUnknownMemberType]
                return
            except (ServiceUnavailable, OSError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(interval_s)

    def ping(self) -> bool:
        try:
            self.driver.verify_connectivity()  # pyright: ignore[reportUnknownMemberType]
        except Exception:
            return False
        return True

    def _read(self, query: LiteralString, **params: Any) -> list[dict[str, Any]]:
        records, _, _ = self.driver.execute_query(
            query, parameters_=params, database_=self.database, routing_=RoutingControl.READ
        )
        return [record.data() for record in records]

    def _write(self, query: LiteralString, **params: Any) -> dict[str, Any]:
        summary = self.driver.execute_query(
            query, parameters_=params, database_=self.database
        ).summary
        counters = summary.counters
        return {
            "nodes_deleted": counters.nodes_deleted,
            "relationships_deleted": counters.relationships_deleted,
        }

    def ensure_schema(self) -> None:
        self._write(
            "CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE"
        )
        self._write("CREATE INDEX entity_project IF NOT EXISTS FOR (n:Entity) ON (n.project)")
        self._write("CREATE INDEX entity_origin IF NOT EXISTS FOR (n:Entity) ON (n.origin)")

    def write(self, graph: Graph, origin: str = CORPUS) -> WriteSummary:
        """Upsert ``graph`` and remove what an earlier write of the same origin left
        behind, so a re-sync after a document is removed drops it from the graph."""
        sync = uuid.uuid4().hex
        by_label: dict[NodeLabel, list[dict[str, Any]]] = defaultdict(list)
        for node in graph.nodes:
            by_label[node.label].append({"id": node.id, "name": node.name, "props": node.props})
        for label, rows in by_label.items():
            query = _query(
                "UNWIND $rows AS row MERGE (n:Entity {id: row.id}) "
                f"SET n:{NodeLabel(label).value}, n.name = row.name, n.label = $label, "
                "n.origin = $origin, n.sync = $sync SET n += row.props"
            )
            for chunk in _chunks(rows):
                self._write(query, rows=chunk, label=label.value, origin=origin, sync=sync)
        by_type: dict[EdgeType, list[dict[str, Any]]] = defaultdict(list)
        for edge in graph.edges:
            by_type[edge.type].append(
                {"source": edge.source, "target": edge.target, "props": edge.props}
            )
        for edge_type, rows in by_type.items():
            query = _query(
                "UNWIND $rows AS row "
                "MATCH (a:Entity {id: row.source}) MATCH (b:Entity {id: row.target}) "
                f"MERGE (a)-[r:{EdgeType(edge_type).value}]->(b) "
                "SET r.origin = $origin, r.sync = $sync SET r += row.props"
            )
            for chunk in _chunks(rows):
                self._write(query, rows=chunk, origin=origin, sync=sync)
        edges = self._write(
            "MATCH ()-[r]->() WHERE r.origin = $origin AND r.sync <> $sync DELETE r",
            origin=origin,
            sync=sync,
        )
        nodes = self._write(
            "MATCH (n:Entity {origin: $origin}) WHERE n.sync <> $sync DETACH DELETE n",
            origin=origin,
            sync=sync,
        )
        return WriteSummary(
            sync=sync,
            nodes=len(graph.nodes),
            edges=len(graph.edges),
            pruned_nodes=int(nodes["nodes_deleted"]),
            pruned_edges=int(edges["relationships_deleted"]),
        )

    def clear(self) -> None:
        """Delete every node. For tests and local resets only."""
        self._write("MATCH (n:Entity) DETACH DELETE n")

    # ------------------------------------------------------------------ reads

    def _nodes(self, rows: list[dict[str, Any]]) -> list[GraphNode]:
        return [
            GraphNode(
                id=row["id"],
                label=NodeLabel(row["label"]),
                name=row["name"],
                props=_props(row["props"]),
            )
            for row in rows
            if row.get("id") is not None
        ]

    def _graph(self, nodes: list[GraphNode]) -> Graph:
        ids = [n.id for n in nodes]
        rows = self._read(
            "MATCH (a:Entity)-[r]->(b:Entity) WHERE a.id IN $ids AND b.id IN $ids "
            "RETURN a.id AS source, type(r) AS type, b.id AS target, properties(r) AS props",
            ids=ids,
        )
        builder = GraphBuilder()
        for node in nodes:
            builder.node(node.id, node.label, node.name, **node.props)
        for row in rows:
            builder.edge(
                row["source"], EdgeType(row["type"]), row["target"], **_props(row["props"])
            )
        return builder.build()

    def stats(self) -> GraphStats:
        nodes = self._read("MATCH (n:Entity) RETURN n.label AS key, count(*) AS count")
        edges = self._read(
            "MATCH (:Entity)-[r]->(:Entity) RETURN type(r) AS key, count(*) AS count"
        )
        return GraphStats(
            nodes=dict(sorted((row["key"], int(row["count"])) for row in nodes)),
            edges=dict(sorted((row["key"], int(row["count"])) for row in edges)),
        )

    def projects(self) -> list[str]:
        rows = self._read("MATCH (p:Project) RETURN p.project AS project ORDER BY project")
        return [str(row["project"]) for row in rows]

    def subgraph(self, project: str, package: str | None = None) -> Graph:
        """Same answer as :func:`releasegate_graph.insights.subgraph`."""
        rows = self._read(
            "MATCH (n:Entity) WHERE n.project = $project "
            "AND ($package IS NULL OR n.package = $package OR n:Project) "
            "WITH collect(n) AS core "
            "OPTIONAL MATCH (c:Entity)--(m:Entity) WHERE c IN core AND (m:Person OR m:Vendor) "
            "WITH core, collect(DISTINCT m) AS shared "
            "UNWIND core + [x IN shared WHERE NOT x IN core] AS n "
            "RETURN n.id AS id, n.label AS label, n.name AS name, properties(n) AS props",
            project=project,
            package=package,
        )
        return self._graph(self._nodes(rows))

    def neighborhood(self, node_id: str, depth: int = 1, limit: int = 150) -> Graph:
        """A node and what lies within ``depth`` hops of it (1 or 2)."""
        query = (
            "MATCH (s:Entity {id: $id}) OPTIONAL MATCH (s)-[*1..2]-(m:Entity) "
            if depth >= 2
            else "MATCH (s:Entity {id: $id}) OPTIONAL MATCH (s)--(m:Entity) "
        )
        rows = self._read(
            _query(
                query + "WITH s, collect(DISTINCT m)[..$limit] AS near "
                "UNWIND [s] + [x IN near WHERE x <> s] AS n "
                "RETURN n.id AS id, n.label AS label, n.name AS name, properties(n) AS props"
            ),
            id=node_id,
            limit=limit,
        )
        return self._graph(self._nodes(rows))

    def search(self, text: str, limit: int = 20) -> list[GraphNode]:
        rows = self._read(
            "MATCH (n:Entity) WHERE toLower(n.name) CONTAINS toLower($text) "
            "RETURN n.id AS id, n.label AS label, n.name AS name, properties(n) AS props "
            "ORDER BY size(n.name), n.name LIMIT $limit",
            text=text,
            limit=limit,
        )
        return self._nodes(rows)

    def vendors(self) -> list[VendorExposure]:
        """Same answer as :func:`releasegate_graph.insights.vendor_exposure`."""
        rows = self._read(
            "MATCH (v:Vendor)<-[:SUPPLIED_BY]-(o:PurchaseOrder) "
            "OPTIONAL MATCH (o)<-[rev:REVISION_OF]-(:Document) "
            "WITH v, o, count(rev) AS revisions "
            "RETURN v.id AS vendor_id, v.name AS name, collect(o.project) AS projects, "
            "[x IN collect(CASE WHEN o.package IS NULL THEN NULL "
            "ELSE o.project + '/' + o.package END) WHERE x IS NOT NULL] AS packages, "
            "count(o) AS orders, sum(revisions) AS revisions"
        )
        out = [
            VendorExposure(
                vendor_id=row["vendor_id"],
                name=row["name"],
                projects=sorted({str(p) for p in row["projects"] if p}),
                packages=sorted({str(p) for p in row["packages"]}),
                orders=int(row["orders"]),
                revisions=int(row["revisions"]),
            )
            for row in rows
        ]
        return sorted(out, key=lambda r: (-r.orders, r.name))

    def vendor_scorecard(self) -> list[VendorScorecard]:
        """Same answer as :func:`releasegate_graph.insights.vendor_scorecard`.

        Reads the part of the graph the scorecard rests on (vendors, orders, packages,
        PO revision documents and the counted package documents) and counts it with the
        same function, so both sources apply one set of rules.
        """
        rows = self._read(
            "MATCH (n:Entity) "
            "WHERE n:Vendor OR n:PurchaseOrder OR n:Package "
            "OR (n:Document AND (EXISTS { (n)-[:REVISION_OF]->(:PurchaseOrder) } "
            "OR (n.doc_type IN $doc_types AND EXISTS { (n)-[:FILED_UNDER]->(:Package) }))) "
            "RETURN n.id AS id, n.label AS label, n.name AS name, properties(n) AS props",
            doc_types=list(SCORECARD_DOC_TYPES),
        )
        return vendor_scorecard(self._graph(self._nodes(rows)))

    def people(self) -> list[PersonActivity]:
        """Same answer as :func:`releasegate_graph.insights.people_activity`."""
        rows = self._read(
            "MATCH (p:Person) "
            "OPTIONAL MATCH (p)-[:SENT]->(s:Document) "
            "WITH p, collect(DISTINCT s) AS sent "
            "OPTIONAL MATCH (r:Document)-[:SENT_TO]->(p) "
            "WITH p, sent, collect(DISTINCT r) AS received "
            "WITH p, sent, received, sent + [d IN received WHERE NOT d IN sent] AS docs "
            "RETURN p.id AS person_id, p.name AS name, p.address AS address, p.domain AS domain, "
            "size(sent) AS sent, size(received) AS received, "
            "[d IN docs | d.project] AS projects, "
            "[d IN docs WHERE d.package IS NOT NULL | d.project + '/' + d.package] AS packages"
        )
        out = [
            PersonActivity(
                person_id=row["person_id"],
                name=row["name"],
                address=row["address"] or row["name"],
                domain=row["domain"],
                sent=int(row["sent"]),
                received=int(row["received"]),
                projects=sorted({str(p) for p in row["projects"] if p}),
                packages=sorted({str(p) for p in row["packages"]}),
            )
            for row in rows
        ]
        return sorted(out, key=lambda r: (-(r.sent + r.received), r.address))


__all__ = ["CORPUS", "GraphStore", "WriteSummary"]
