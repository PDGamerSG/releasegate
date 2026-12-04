from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from releasegate_core.enums import ClockBasis, Disposition, PackageType
from releasegate_synth.scenario.model import (
    EarlyReleaseMessage,
    NoteClosureMessage,
    PackageScenario,
    ScenarioError,
    load_package,
    load_project,
)

SCENARIOS = Path(__file__).parent / "scenarios"


def _raw(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((SCENARIOS / name).read_text(encoding="utf-8"))
    return data


def test_project_file_loads_its_packages() -> None:
    project, packages = load_project(SCENARIOS / "project.yaml")
    assert project.project == "ALPHA"
    assert [p.package.tag for p in packages] == ["SWGR-A", "XFMR-2"]
    assert project.schedule.factory_calendar is not None
    assert project.authority.entries[2].person == "owner.owner_representative"


def test_package_scenario_fields() -> None:
    scenario = load_package(SCENARIOS / "swgr-a.yaml")
    assert scenario.package.type is PackageType.SWITCHGEAR
    assert scenario.cases == [1, 3, 12]
    assert scenario.purchase_order.revisions[0].attributes["main_bus_ampacity"] == "4000 A"
    review = scenario.submittals[1].review
    assert review is not None
    assert review.disposition is Disposition.APPROVED_AS_NOTED
    assert [n.category for n in review.notes] == ["coordination", "editorial"]
    messages = scenario.threads[0].messages
    assert isinstance(messages[1], NoteClosureMessage)
    assert messages[1].sent.hour == 11


def test_other_scenario_sections() -> None:
    scenario = load_package(SCENARIOS / "xfmr-2.yaml")
    assert scenario.quote is not None
    assert scenario.quote.lead_time.basis is ClockBasis.UNSTATED
    assert scenario.delegations[0].format == "both"
    assert isinstance(scenario.threads[0].messages[0], EarlyReleaseMessage)
    assert scenario.addenda[0].attributes == {"impedance": "6.5% Z"}


@pytest.mark.parametrize(
    "ref", ["engineer", "engineer.EOR", "designer.engineer_of_record", "owner.owner_rep.0"]
)
def test_party_references_are_checked(ref: str) -> None:
    data = _raw("swgr-a.yaml")
    data["purchase_order"]["signer"] = ref
    with pytest.raises(ValidationError):
        PackageScenario.model_validate(data)


def test_unknown_keys_are_rejected() -> None:
    data = _raw("swgr-a.yaml")
    data["package"]["colour"] = "grey"
    with pytest.raises(ValidationError, match="colour"):
        PackageScenario.model_validate(data)


def test_out_of_order_po_revisions_are_rejected() -> None:
    data = _raw("swgr-a.yaml")
    data["purchase_order"]["revisions"][0]["issued"] = "2026-05-01"
    with pytest.raises(ValidationError, match="date order"):
        PackageScenario.model_validate(data)


def test_an_approved_review_cannot_carry_comments() -> None:
    data = _raw("swgr-a.yaml")
    data["submittals"][1]["review"]["disposition"] = "approved"
    with pytest.raises(ValidationError, match="has no comments"):
        PackageScenario.model_validate(data)


def test_a_review_cannot_precede_its_submittal() -> None:
    data = _raw("swgr-a.yaml")
    data["submittals"][0]["review"]["reviewed_on"] = "2026-06-20"
    with pytest.raises(ValidationError, match="before it was issued"):
        PackageScenario.model_validate(data)


def test_copies_must_name_a_known_degradation() -> None:
    data = _raw("swgr-a.yaml")
    data["purchase_order"]["copies"] = ["native", "flatbed-awful"]
    with pytest.raises(ValidationError):
        PackageScenario.model_validate(data)


def test_scenarios_must_be_marked_synthetic() -> None:
    data = _raw("swgr-a.yaml")
    data["synthetic"] = False
    with pytest.raises(ValidationError):
        PackageScenario.model_validate(data)


def test_loader_checks_the_schema_line(tmp_path: Path) -> None:
    path = tmp_path / "x.yaml"
    path.write_text("schema: something-else/1\n", encoding="utf-8")
    with pytest.raises(ScenarioError, match="releasegate-scenario/1"):
        load_package(path)
    path.write_text("- a list\n", encoding="utf-8")
    with pytest.raises(ScenarioError, match="mapping"):
        load_package(path)


def test_a_project_rejects_two_scenarios_for_one_tag(tmp_path: Path) -> None:
    project = _raw("project.yaml")
    project["packages"] = ["a.yaml", "b.yaml"]
    for name, scenario_id in (("a.yaml", "first"), ("b.yaml", "second")):
        data = _raw("swgr-a.yaml")
        data["id"] = scenario_id
        (tmp_path / name).write_text(json.dumps(data, default=str), encoding="utf-8")
    (tmp_path / "project.yaml").write_text(json.dumps(project, default=str), encoding="utf-8")
    with pytest.raises(ScenarioError, match="same package tag"):
        load_project(tmp_path / "project.yaml")
