"""Where the graph tools read from: Neo4j when it is configured, else the project folders.

Both sources answer the same questions with the same shapes. The in-memory source
projects the folders once, on first use, with the same deterministic projection that
fills Neo4j, so an MCP client without a graph database still gets real answers.
"""

from __future__ import annotations

import logging
from collections import deque
from pathlib import Path
from threading import Lock, Thread
from typing import Protocol

from releasegate_graph.insights import (
    GraphStats,
    PersonActivity,
    VendorExposure,
    VendorScorecard,
    people_activity,
    stats,
    subgraph,
    vendor_exposure,
    vendor_scorecard,
)
from releasegate_graph.model import Graph, GraphBuilder, GraphNode, NodeLabel
from releasegate_graph.project import project_corpus

log = logging.getLogger(__name__)


class GraphSource(Protocol):
    """The read questions the graph tools ask, as both sources answer them."""

    def stats(self) -> GraphStats: ...
    def projects(self) -> list[str]: ...
    def subgraph(self, project: str, package: str | None = None) -> Graph: ...
    def neighborhood(self, node_id: str, depth: int = 1, limit: int = 150) -> Graph: ...
    def search(self, text: str, limit: int = 20) -> list[GraphNode]: ...
    def vendors(self) -> list[VendorExposure]: ...
    def vendor_scorecard(self) -> list[VendorScorecard]: ...
    def people(self) -> list[PersonActivity]: ...


class MemoryGraph:
    """A :class:`GraphSource` over a graph held in memory."""

    def __init__(self, graph: Graph) -> None:
        self.graph = graph
        self._by_id = {n.id: n for n in graph.nodes}
        self._near: dict[str, list[str]] = {n.id: [] for n in graph.nodes}
        for edge in graph.edges:
            self._near[edge.source].append(edge.target)
            self._near[edge.target].append(edge.source)

    def stats(self) -> GraphStats:
        return stats(self.graph)

    def projects(self) -> list[str]:
        return sorted(
            str(n.props.get("project", n.name)) for n in self.graph.of_label(NodeLabel.PROJECT)
        )

    def subgraph(self, project: str, package: str | None = None) -> Graph:
        return subgraph(self.graph, project, package)

    def neighborhood(self, node_id: str, depth: int = 1, limit: int = 150) -> Graph:
        """A node and up to ``limit`` nodes within ``depth`` hops, breadth first."""
        if node_id not in self._by_id:
            return Graph()
        seen = {node_id: 0}
        queue = deque([node_id])
        while queue and len(seen) <= limit:
            here = queue.popleft()
            if seen[here] >= depth:
                continue
            for there in self._near[here]:
                if there not in seen and len(seen) <= limit:
                    seen[there] = seen[here] + 1
                    queue.append(there)
        builder = GraphBuilder()
        for node in self.graph.nodes:
            if node.id in seen:
                builder.node(node.id, node.label, node.name, **node.props)
        for edge in self.graph.edges:
            if edge.source in seen and edge.target in seen:
                builder.edge(edge.source, edge.type, edge.target, **edge.props)
        return builder.build()

    def search(self, text: str, limit: int = 20) -> list[GraphNode]:
        needle = text.casefold()
        found = [n for n in self.graph.nodes if needle in n.name.casefold()]
        found.sort(key=lambda n: (len(n.name), n.name))
        return found[:limit]

    def vendors(self) -> list[VendorExposure]:
        return vendor_exposure(self.graph)

    def vendor_scorecard(self) -> list[VendorScorecard]:
        return vendor_scorecard(self.graph)

    def people(self) -> list[PersonActivity]:
        return people_activity(self.graph)


class FolderGraph:
    """Projects the project folders under ``root`` the first time a question needs them."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._memory: MemoryGraph | None = None
        self._lock = Lock()

    def load(self) -> MemoryGraph:
        with self._lock:
            if self._memory is None:
                if not self.root.is_dir():
                    raise FileNotFoundError(f"no project folders at {self.root}")
                self._memory = MemoryGraph(project_corpus(self.root))
            return self._memory

    def warm(self) -> Thread:
        """Project the folders in the background, so the first question is quick."""

        def run() -> None:
            try:
                self.load()
            except Exception as error:  # a failed warm-up is retried on first use
                log.warning("graph warm-up failed: %s", error)

        thread = Thread(target=run, name="graph-warm-up", daemon=True)
        thread.start()
        return thread

    def stats(self) -> GraphStats:
        return self.load().stats()

    def projects(self) -> list[str]:
        return self.load().projects()

    def subgraph(self, project: str, package: str | None = None) -> Graph:
        return self.load().subgraph(project, package)

    def neighborhood(self, node_id: str, depth: int = 1, limit: int = 150) -> Graph:
        return self.load().neighborhood(node_id, depth, limit)

    def search(self, text: str, limit: int = 20) -> list[GraphNode]:
        return self.load().search(text, limit)

    def vendors(self) -> list[VendorExposure]:
        return self.load().vendors()

    def vendor_scorecard(self) -> list[VendorScorecard]:
        return self.load().vendor_scorecard()

    def people(self) -> list[PersonActivity]:
        return self.load().people()


__all__ = ["FolderGraph", "GraphSource", "MemoryGraph"]
