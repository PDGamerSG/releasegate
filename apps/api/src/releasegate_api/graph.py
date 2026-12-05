"""The evidence graph, read from Neo4j (``/v1/graph``).

Every route is read-only. The graph is filled by ``python -m releasegate_graph sync``
from the project document folders. When no Neo4j is configured, or it does not answer,
the routes answer 503 as a problem document and the web app falls back to its snapshot.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from neo4j.exceptions import Neo4jError, ServiceUnavailable, SessionExpired

from releasegate_api.problems import ProblemError
from releasegate_api.resources import Resources, get_resources
from releasegate_graph.insights import (
    GraphStats,
    PersonActivity,
    VendorExposure,
    VendorScorecard,
)
from releasegate_graph.model import Graph, GraphNode
from releasegate_graph.store import GraphStore

router = APIRouter(prefix="/graph", tags=["graph"])

UNAVAILABLE = "graph-unavailable"


def _store(resources: Annotated[Resources, Depends(get_resources)]) -> GraphStore:
    if resources.graph is None:
        raise ProblemError(503, UNAVAILABLE, "No graph database is configured on this server.")
    return resources.graph


Store = Annotated[GraphStore, Depends(_store)]


def _ask[T](question: Callable[[], T]) -> T:
    try:
        return question()
    except (ServiceUnavailable, SessionExpired, OSError) as error:
        raise ProblemError(503, UNAVAILABLE, "The graph database did not answer.") from error
    except Neo4jError as error:
        raise ProblemError(
            502, "graph-error", f"The graph database refused the query ({error.code})."
        ) from error


@router.get("/stats", summary="Count nodes by label and relationships by type")
def graph_stats(store: Store) -> GraphStats:
    return _ask(store.stats)


@router.get("/projects", summary="Projects in the graph")
def graph_projects(store: Store) -> list[str]:
    return _ask(store.projects)


@router.get(
    "/projects/{project}",
    summary="One project's graph",
    description="Documents, packages, orders and their links, with the people and vendors "
    "linked to them. With `package`, only that package's part.",
)
def project_graph(
    project: str,
    store: Store,
    package: Annotated[str | None, Query(max_length=60)] = None,
) -> Graph:
    return _ask(lambda: store.subgraph(project.upper(), package))


@router.get("/neighborhood", summary="A node and what lies within one or two hops")
def neighborhood(
    store: Store,
    node: Annotated[
        str, Query(min_length=3, max_length=200, description="Node id, e.g. po:ALPHA/PO-ALPHA-1001")
    ],
    depth: Annotated[int, Query(ge=1, le=2)] = 1,
    limit: Annotated[int, Query(ge=1, le=300)] = 150,
) -> Graph:
    found = _ask(lambda: store.neighborhood(node, depth, limit))
    if not found.nodes:
        raise ProblemError(404, "graph-node-not-found", f"No node {node!r} in the graph.")
    return found


@router.get("/search", summary="Find nodes by name")
def search(
    store: Store,
    q: Annotated[str, Query(min_length=2, max_length=80)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[GraphNode]:
    return _ask(lambda: store.search(q, limit))


@router.get("/vendors", summary="Vendors with their orders across projects")
def vendors(store: Store) -> list[VendorExposure]:
    return _ask(store.vendors)


@router.get(
    "/vendors/scorecard",
    summary="Each vendor's delivery-risk signals, counted and cited",
    description="For each vendor: PO revisions reissued, holds, cancellations and unsigned "
    "revisions printed on its orders, and the review comment and submittal documents filed "
    "under packages that only it supplies. Every count lists the documents it rests on. "
    "There is no score or prediction, and a zero means no such document is on file.",
)
def vendor_scorecard(store: Store) -> list[VendorScorecard]:
    return _ask(store.vendor_scorecard)


@router.get("/people", summary="People on project email, busiest first")
def people(store: Store) -> list[PersonActivity]:
    return _ask(store.people)
