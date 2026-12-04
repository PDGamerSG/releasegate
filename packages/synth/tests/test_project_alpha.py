"""Project Alpha matches the demo script (SPEC §23), and the committed set is current."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from releasegate_core.enums import ClockBasis, Disposition
from releasegate_synth.registry import World
from releasegate_synth.scenario.labels import SetLabels
from releasegate_synth.scenario.model import (
    NoteClosureMessage,
    PackageScenario,
    ProjectFile,
    load_project,
)
from releasegate_synth.scenario.output import manifest_for
from releasegate_synth.scenario.render import RenderedSet, render_project

ROOT = Path(__file__).resolve().parents[3]
SCENARIO = ROOT / "data" / "scenarios" / "alpha" / "project.yaml"
DOCUMENTS = ROOT / "data" / "synthetic" / "ALPHA"
LABELS = ROOT / "data" / "labels" / "ALPHA.json"
POLICY = ROOT / "policies" / "alpha.yaml"


@pytest.fixture(scope="module")
def alpha() -> tuple[ProjectFile, dict[str, PackageScenario]]:
    project, packages = load_project(SCENARIO)
    return project, {p.package.tag: p for p in packages}


@pytest.fixture(scope="module")
def rendered(world: World, alpha: tuple[ProjectFile, dict[str, PackageScenario]]) -> RenderedSet:
    project, packages = alpha
    return render_project(world, project, list(packages.values()))


def _policy() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(POLICY.read_text(encoding="utf-8"))
    return data


def _slack(project: ProjectFile, scenario: PackageScenario) -> int:
    """SPEC §7.1 for a from_release quote in calendar weeks, in calendar days."""
    quote = scenario.quote
    assert quote is not None
    assert quote.transit_days is not None
    buffer = int(_policy()["window"]["site_buffer_days"])
    latest = (
        scenario.package.schedule.ros_date
        - timedelta(days=buffer + quote.transit_days)
        - timedelta(weeks=quote.lead_time.max_weeks)
    )
    return (latest - project.as_of).days


def test_six_packages(alpha: tuple[ProjectFile, dict[str, PackageScenario]]) -> None:
    project, packages = alpha
    assert project.as_of == date(2026, 12, 7)
    assert sorted(packages) == ["GEN-1", "SWBD-1", "SWGR-A", "SWGR-B", "UPS-1", "XFMR-2"]


def test_swgr_a_po_rev_3_has_4000_a_against_3200_a_approved(
    alpha: tuple[ProjectFile, dict[str, PackageScenario]],
) -> None:
    swgr = alpha[1]["SWGR-A"]
    assert len(swgr.purchase_order.revisions) == 3
    rev3 = swgr.purchase_order.revisions[2]
    assert rev3.attributes["main_bus_ampacity"] == "4000 A"
    approved = swgr.submittals[-1]
    assert approved.review is not None
    assert approved.review.disposition is Disposition.APPROVED
    assert swgr.package.attributes["main_bus_ampacity"] == "3200 A"
    assert "main_bus_ampacity" not in approved.attributes
    assert approved.review.reviewed_on < rev3.issued


def test_xfmr_2_quote_basis_is_ambiguous(
    alpha: tuple[ProjectFile, dict[str, PackageScenario]],
) -> None:
    quote = alpha[1]["XFMR-2"].quote
    assert quote is not None
    assert quote.lead_time.basis is ClockBasis.UNSTATED


def test_gen_1_is_six_days_past_its_window_and_the_rest_are_open(
    alpha: tuple[ProjectFile, dict[str, PackageScenario]],
) -> None:
    project, packages = alpha
    assert _slack(project, packages["GEN-1"]) == -6
    for tag in ("SWGR-A", "UPS-1", "SWGR-B", "SWBD-1"):
        assert _slack(project, packages[tag]) > 0, tag


def test_swgr_b_early_release_covers_the_as_of_date(
    alpha: tuple[ProjectFile, dict[str, PackageScenario]],
) -> None:
    project, packages = alpha
    release = packages["SWGR-B"].threads[0].messages[-1]
    assert release.kind == "early_release"
    assert release.start <= project.as_of <= release.end
    authorized = [e.person for e in project.authority.entries if "early_release" in e.actions]
    assert release.sender in authorized
    assert project.contract.early_release_allowed


def test_note_closures_by_policy_category(
    alpha: tuple[ProjectFile, dict[str, PackageScenario]],
) -> None:
    blocking = set(_policy()["notes"]["categories"]["blocking"])
    packages = alpha[1]
    swbd_review = packages["SWBD-1"].submittals[0].review
    assert swbd_review is not None
    assert swbd_review.notes[0].category in blocking
    swbd_reply = packages["SWBD-1"].threads[0].messages[-1]
    assert isinstance(swbd_reply, NoteClosureMessage)
    assert swbd_reply.closes is False
    gen_review = packages["GEN-1"].submittals[0].review
    assert gen_review is not None
    assert gen_review.notes[0].category in blocking
    gen_reply = packages["GEN-1"].threads[0].messages[-1]
    assert isinstance(gen_reply, NoteClosureMessage)
    assert gen_reply.closes is True
    ups_review = packages["UPS-1"].submittals[0].review
    assert ups_review is not None
    assert not {n.category for n in ups_review.notes} & blocking


def test_committed_set_matches_a_fresh_render(rendered: RenderedSet) -> None:
    committed = json.loads((DOCUMENTS / "manifest.json").read_text(encoding="utf-8"))
    assert committed == manifest_for(rendered)
    labels = SetLabels.model_validate_json(LABELS.read_text(encoding="utf-8"))
    assert labels == rendered.labels


def test_set_is_small_enough_to_commit(rendered: RenderedSet) -> None:
    assert sum(len(f.content) for f in rendered.files) < 10_000_000
