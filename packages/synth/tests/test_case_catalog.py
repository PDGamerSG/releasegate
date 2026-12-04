"""The adversarial case catalog (SPEC §18) in Delta, Epsilon and Zeta.

Every case in the catalog must appear several times, in different formats. A format here
is what a reader meets: the document layouts, the kinds of copy (native, scanned, faxed or
photographed) and the file types. Each case folder carries a one-line description of what
it tests, which goes to the labels and never to a document.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path, PurePosixPath

import pytest

from releasegate_synth.scenario.labels import ScenarioLabels, SetLabels
from releasegate_synth.scenario.model import PackageScenario, load_project

from .test_data_sets import ROOT, layouts_of

CASE_PROJECTS = ("delta", "epsilon", "zeta")
MIN_FORMATS = 3
MAX_DESCRIPTION = 160

Format = tuple[frozenset[tuple[str, str]], frozenset[str], frozenset[str]]


def _catalog() -> list[tuple[PackageScenario, ScenarioLabels]]:
    entries: list[tuple[PackageScenario, ScenarioLabels]] = []
    for name in CASE_PROJECTS:
        project_file = ROOT / "data" / "scenarios" / name / "project.yaml"
        if not project_file.exists():
            continue
        project, scenarios = load_project(project_file)
        labels_file = ROOT / "data" / "labels" / f"{project.project}.json"
        labels = SetLabels.model_validate_json(labels_file.read_text(encoding="utf-8"))
        by_id = {s.scenario_id: s for s in labels.scenarios}
        entries.extend((scenario, by_id[scenario.id]) for scenario in scenarios)
    return entries


def _format(scenario: PackageScenario, labels: ScenarioLabels) -> Format:
    return (
        frozenset(layouts_of(scenario)),
        frozenset(d.copy_kind for d in labels.documents),
        frozenset(PurePosixPath(d.path).suffix for d in labels.documents),
    )


CATALOG = _catalog()


def _project_dirs() -> list[Path]:
    return [ROOT / "data" / "scenarios" / name for name in CASE_PROJECTS]


def test_the_catalog_projects_exist() -> None:
    for folder in _project_dirs():
        assert (folder / "project.yaml").exists()
    assert CATALOG


@pytest.mark.parametrize("entry", CATALOG, ids=lambda e: e[0].id)
def test_each_case_folder_tests_one_case_and_says_what_in_one_line(
    entry: tuple[PackageScenario, ScenarioLabels],
) -> None:
    scenario, _ = entry
    assert len(scenario.cases) == 1
    assert "\n" not in scenario.description.strip()
    assert len(scenario.description) <= MAX_DESCRIPTION


def test_every_case_in_the_catalog_appears_in_several_formats() -> None:
    formats: dict[int, set[Format]] = defaultdict(set)
    for scenario, labels in CATALOG:
        formats[scenario.cases[0]].add(_format(scenario, labels))
    thin = {case: len(found) for case, found in formats.items() if len(found) < MIN_FORMATS}
    assert not thin, f"cases with fewer than {MIN_FORMATS} formats: {thin}"


def test_case_folders_are_unique_across_the_catalog() -> None:
    tags = [scenario.package.tag for scenario, _ in CATALOG]
    assert len(tags) == len(set(tags))


def test_catalog_scenario_files_are_all_listed() -> None:
    for folder in _project_dirs():
        listed = set(load_project(folder / "project.yaml")[0].packages)
        on_disk = {p.name for p in folder.glob("*.yaml")} - {"project.yaml"}
        assert listed == on_disk


def test_the_catalog_covers_every_case_in_at_least_36_folders() -> None:
    assert {scenario.cases[0] for scenario, _ in CATALOG} == set(range(1, 13))
    assert len(CATALOG) >= 36
