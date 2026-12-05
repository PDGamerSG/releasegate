"""Build the evidence graph from document folders.

``python -m releasegate_graph sync data/synthetic``
    Project every folder and write the graph to the Neo4j in ``RG_NEO4J_*``.
``python -m releasegate_graph export data/synthetic --out-dir apps/web/public/graph``
    Write the same graph as JSON files the web app reads when no API is configured.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

from releasegate_graph.insights import (
    people_activity,
    stats,
    subgraph,
    vendor_exposure,
    vendor_scorecard,
)
from releasegate_graph.model import Graph, NodeLabel
from releasegate_graph.project import project_corpus
from releasegate_graph.settings import GraphSettings
from releasegate_graph.store import GraphStore


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"


def snapshot(graph: Graph) -> dict[str, Any]:
    """The index file: what the graph holds, per project, and the cross-project answers."""
    projects: list[dict[str, Any]] = []
    for node in graph.of_label(NodeLabel.PROJECT):
        project = str(node.props.get("project"))
        part = subgraph(graph, project)
        projects.append(
            {
                "project": project,
                "name": node.name,
                "as_of": node.props.get("as_of"),
                "synthetic": node.props.get("synthetic"),
                "packages": sorted(n.name for n in part.of_label(NodeLabel.PACKAGE)),
                "nodes": len(part.nodes),
                "edges": len(part.edges),
            }
        )
    return {
        "schema": "releasegate-graph/1",
        "source": "snapshot",
        "stats": stats(graph).model_dump(),
        "projects": sorted(projects, key=lambda p: p["project"]),
        "vendors": [v.model_dump() for v in vendor_exposure(graph)],
        "scorecard": [c.model_dump(mode="json") for c in vendor_scorecard(graph)],
        "people": [p.model_dump() for p in people_activity(graph)],
    }


def export(graph: Graph, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    index = snapshot(graph)
    for entry in index["projects"]:
        path = out_dir / f"{entry['project']}.json"
        path.write_text(
            _dump(subgraph(graph, entry["project"]).model_dump(mode="json")), encoding="utf-8"
        )
        written.append(path)
    path = out_dir / "index.json"
    path.write_text(_dump(index), encoding="utf-8")
    written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m releasegate_graph")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("sync", "export"):
        command = commands.add_parser(name)
        command.add_argument(
            "root", type=Path, help="folder holding project folders with manifests"
        )
        command.add_argument("--project", action="append", help="only this project; repeatable")
    commands.choices["sync"].add_argument(
        "--wait", type=float, default=60.0, help="seconds to wait for Neo4j"
    )
    commands.choices["export"].add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")

    started = time.monotonic()
    graph = project_corpus(args.root, args.project)
    projected = time.monotonic() - started

    if args.command == "export":
        for path in export(graph, args.out_dir):
            print(f"wrote {path}")
        return 0

    store = GraphStore.from_settings(GraphSettings())
    if store is None:
        print("RG_NEO4J_URI or RG_NEO4J_HOST is not set; nothing to sync to", file=sys.stderr)
        return 2
    try:
        store.wait(args.wait)
        store.ensure_schema()
        summary = store.write(graph)
    finally:
        store.close()
    print(_dump({**summary.model_dump(), "projected_s": round(projected, 1)}), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
