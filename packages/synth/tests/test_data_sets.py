"""Every committed data set is current, small enough to commit, and keeps its own layouts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from releasegate_synth.registry import World
from releasegate_synth.scenario.labels import SetLabels
from releasegate_synth.scenario.model import PackageScenario, load_project
from releasegate_synth.scenario.output import manifest_for
from releasegate_synth.scenario.render import render_project

ROOT = Path(__file__).resolve().parents[3]
PROJECT_FILES = sorted((ROOT / "data" / "scenarios").glob("*/project.yaml"))
MAX_SET_BYTES = 10_000_000


def _layouts(scenario: PackageScenario) -> set[tuple[str, str]]:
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


@pytest.mark.parametrize("project_file", PROJECT_FILES, ids=lambda p: p.parent.name)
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
    assert committed == manifest_for(rendered), "re-render the set and commit it"
    labels_file = ROOT / "data" / "labels" / f"{project.project}.json"
    labels = SetLabels.model_validate_json(labels_file.read_text(encoding="utf-8"))
    assert labels == rendered.labels
    assert sum(len(f.content) for f in rendered.files) < MAX_SET_BYTES


@pytest.mark.parametrize(
    "project_file",
    [p for p in PROJECT_FILES if p.parent.name != "alpha"],
    ids=lambda p: p.parent.name,
)
def test_no_layout_is_shared_with_alpha(project_file: Path) -> None:
    alpha = {
        layout
        for scenario in load_project(ROOT / "data/scenarios/alpha/project.yaml")[1]
        for layout in _layouts(scenario)
    }
    _, scenarios = load_project(project_file)
    for scenario in scenarios:
        shared = _layouts(scenario) & alpha
        assert not shared, f"{scenario.id} reuses Alpha layouts {sorted(shared)}"
