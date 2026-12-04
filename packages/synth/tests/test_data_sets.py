"""Every committed data set is current, small enough to commit, and keeps its own layouts."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from PIL import Image

from releasegate_synth.registry import World
from releasegate_synth.scenario.labels import SetLabels
from releasegate_synth.scenario.model import PackageScenario, load_project
from releasegate_synth.scenario.output import manifest_for
from releasegate_synth.scenario.render import render_project

ROOT = Path(__file__).resolve().parents[3]
PROJECT_FILES = sorted((ROOT / "data" / "scenarios").glob("*/project.yaml"))
DEMO_PROJECTS = ("alpha", "beta", "gamma")
"""The demonstration projects of SPEC §18. The other projects hold the case catalog."""
DEMO_FILES = [p for p in PROJECT_FILES if p.parent.name in DEMO_PROJECTS]
MAX_SET_BYTES = 10_000_000
PHOTO_SUFFIX = ".jpg"
MAX_PHOTO_PIXEL_DIFFERENCE = 2.0
"""Mean absolute difference per channel (0-255) allowed between a committed phone photo
and a fresh render. The perspective warp uses floating-point maths that differs in the
last bits between platforms, so photos rendered on macOS and on Linux can differ by a
few pixel values. A photo of another page or seed differs by tens."""


def layouts_of(scenario: PackageScenario) -> set[tuple[str, str]]:
    used: set[tuple[str, str]] = {
        ("purchase_order", scenario.purchase_order.layout.value),
    }
    for submittal in scenario.submittals:
        used.add(("submittal", submittal.layout.value))
        used.add(("transmittal", submittal.transmittal_layout.value))
        if submittal.review is not None:
            used.add(("transmittal", submittal.review.transmittal_layout.value))
            if submittal.review.notes:
                used.add(("review_comments", submittal.review.comments_layout.value))
    if scenario.quote is not None:
        used.add(("quote", scenario.quote.layout.value))
    return used


def test_project_files_are_found() -> None:
    assert {p.parent.name for p in PROJECT_FILES} >= {"alpha", "beta", "gamma"}


@pytest.mark.parametrize("project_file", DEMO_FILES, ids=lambda p: p.parent.name)
def test_each_project_has_four_to_eight_packages(project_file: Path) -> None:
    _, scenarios = load_project(project_file)
    tags = {scenario.package.tag for scenario in scenarios}
    assert len(tags) == len(scenarios)
    assert 4 <= len(scenarios) <= 8


@pytest.mark.parametrize("project_file", PROJECT_FILES, ids=lambda p: p.parent.name)
def test_committed_set_matches_a_fresh_render(world: World, project_file: Path) -> None:
    project, scenarios = load_project(project_file)
    rendered = render_project(world, project, scenarios)
    documents = ROOT / "data" / "synthetic" / project.project
    committed = json.loads((documents / "manifest.json").read_text(encoding="utf-8"))
    fresh = manifest_for(rendered)
    assert _without_photo_bytes(committed) == _without_photo_bytes(fresh), (
        "re-render the set and commit it"
    )
    for rendered_file in rendered.files:
        if rendered_file.path.endswith(PHOTO_SUFFIX):
            on_disk = (ROOT / "data" / "synthetic" / rendered_file.path).read_bytes()
            assert _photo_difference(on_disk, rendered_file.content) < (
                MAX_PHOTO_PIXEL_DIFFERENCE
            ), f"{rendered_file.path} no longer matches a fresh render"
    labels_file = ROOT / "data" / "labels" / f"{project.project}.json"
    labels = SetLabels.model_validate_json(labels_file.read_text(encoding="utf-8"))
    assert _without_photo_bytes(labels.model_dump(mode="json")) == _without_photo_bytes(
        rendered.labels.model_dump(mode="json")
    )
    assert sum(len(f.content) for f in rendered.files) < MAX_SET_BYTES


def _without_photo_bytes(value: Any) -> Any:
    """``value`` with the hash and size of every photo entry blanked."""
    if isinstance(value, dict):
        entry = {k: _without_photo_bytes(v) for k, v in cast(dict[str, Any], value).items()}
        if str(entry.get("path", "")).endswith(PHOTO_SUFFIX):
            entry.pop("sha256", None)
            entry.pop("bytes", None)
        return entry
    if isinstance(value, list):
        return [_without_photo_bytes(item) for item in cast(list[Any], value)]
    return value


def _photo_difference(first: bytes, second: bytes) -> float:
    with Image.open(io.BytesIO(first)) as a, Image.open(io.BytesIO(second)) as b:
        if a.size != b.size or a.mode != b.mode:
            return float("inf")
        left = np.asarray(a, dtype=np.int16)
        right = np.asarray(b, dtype=np.int16)
    return float(np.abs(left - right).mean())


@pytest.mark.parametrize(
    "project_file",
    [p for p in DEMO_FILES if p.parent.name != "alpha"],
    ids=lambda p: p.parent.name,
)
def test_no_layout_is_shared_with_alpha(project_file: Path) -> None:
    alpha = {
        layout
        for scenario in load_project(ROOT / "data/scenarios/alpha/project.yaml")[1]
        for layout in layouts_of(scenario)
    }
    _, scenarios = load_project(project_file)
    for scenario in scenarios:
        shared = layouts_of(scenario) & alpha
        assert not shared, f"{scenario.id} reuses Alpha layouts {sorted(shared)}"
