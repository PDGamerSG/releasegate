"""Write a rendered set to disk: documents in one folder, generator labels in another.

The documents folder holds what a user would upload, plus a manifest of file names and
hashes, and nothing that says what a file is. The labels go to a separate root that the
product never reads. The two roots may not overlap, so a labels file can never be
uploaded by accident along with the documents.
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from releasegate_synth.scenario.model import ScenarioError, load_project
from releasegate_synth.scenario.render import RenderedSet, render_project
from releasegate_synth.world import DEFAULT_SEED, generate_world

MANIFEST = "manifest.json"
MANIFEST_SCHEMA = "releasegate-manifest/1"
GENERATOR = "releasegate-synth"


@dataclass(frozen=True)
class WrittenSet:
    documents: Path
    """The project's folder under the documents root."""
    manifest: Path
    labels: Path


def _inside(path: Path, other: Path) -> bool:
    return path == other or other in path.parents


def check_roots(documents_root: Path, labels_root: Path) -> tuple[Path, Path]:
    documents = documents_root.resolve()
    labels = labels_root.resolve()
    if _inside(documents, labels) or _inside(labels, documents):
        raise ScenarioError("the documents and labels folders must be separate trees")
    return documents, labels


def _clear(folder: Path) -> None:
    """Remove a previous render of this project, and nothing else."""
    if not folder.exists():
        return
    manifest = folder / MANIFEST
    try:
        generator = json.loads(manifest.read_text(encoding="utf-8")).get("generator")
    except (OSError, ValueError):
        generator = None
    if generator != GENERATOR:
        raise ScenarioError(f"{folder} exists and was not written by {GENERATOR}")
    shutil.rmtree(folder)


def manifest_for(rendered: RenderedSet) -> dict[str, object]:
    prefix = f"{rendered.project}/"
    files = sorted(rendered.files, key=lambda f: f.path)
    return {
        "schema": MANIFEST_SCHEMA,
        "generator": GENERATOR,
        "synthetic": True,
        "project": rendered.project,
        "as_of": rendered.labels.as_of.isoformat(),
        "files": [
            {
                "path": f.path.removeprefix(prefix),
                "sha256": f.label.sha256,
                "bytes": len(f.content),
            }
            for f in files
        ],
    }


def write_set(rendered: RenderedSet, documents_root: Path, labels_root: Path) -> WrittenSet:
    documents, labels = check_roots(documents_root, labels_root)
    folder = documents / rendered.project
    _clear(folder)
    for rendered_file in rendered.files:
        target = documents / rendered_file.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(rendered_file.content)
    manifest = folder / MANIFEST
    manifest.write_text(json.dumps(manifest_for(rendered), indent=2) + "\n", encoding="utf-8")
    labels.mkdir(parents=True, exist_ok=True)
    label_file = labels / f"{rendered.project}.json"
    payload = rendered.labels.model_dump(mode="json", by_alias=True)
    label_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return WrittenSet(documents=folder, manifest=manifest, labels=label_file)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m releasegate_synth.scenario",
        description="Render a project file and its package scenarios into a document set.",
    )
    parser.add_argument("project", type=Path, help="releasegate-project/1 YAML file")
    parser.add_argument("--documents", type=Path, required=True, help="documents root")
    parser.add_argument("--labels", type=Path, required=True, help="generator labels root")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="world seed")
    args = parser.parse_args(argv)
    project_file, scenarios = load_project(args.project)
    rendered = render_project(generate_world(args.seed), project_file, scenarios)
    written = write_set(rendered, args.documents, args.labels)
    total = sum(len(f.content) for f in rendered.files)
    print(
        f"{rendered.project}: {len(rendered.files)} files ({total / 1e6:.1f} MB) in "
        f"{written.documents}; labels in {written.labels}"
    )
    return 0
