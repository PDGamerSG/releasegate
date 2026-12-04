"""The example policies under policies/ load and differ where the scenarios need them to."""

from pathlib import Path

import pytest

from releasegate_core.enums import PackageType, Role, WeekType
from releasegate_core.policy import Policy, load_policy

ROOT = Path(__file__).resolve().parents[1]
POLICY_FILES = sorted((ROOT / "policies").glob("*.yaml"))


@pytest.mark.parametrize("path", POLICY_FILES, ids=[p.stem for p in POLICY_FILES])
def test_example_policy_loads_and_is_synthetic(path: Path) -> None:
    policy = load_policy(path, relative_to=ROOT)
    assert policy.synthetic is True
    assert "synthetic" in policy.project_name
    assert policy.project_id == path.stem.upper()
    assert policy.source == f"policies/{path.name}"


def load(name: str) -> Policy:
    return load_policy(ROOT / "policies" / f"{name}.yaml", relative_to=ROOT)


def test_example_projects_exist() -> None:
    assert [p.stem for p in POLICY_FILES] == ["alpha", "beta", "delta", "epsilon", "gamma", "zeta"]


@pytest.mark.parametrize("name", ["delta", "epsilon", "zeta"])
def test_case_catalog_projects_share_the_baseline_rules(name: str) -> None:
    alpha, case = load("alpha"), load(name)
    for section in ("notes", "approvals", "commercial", "early_release", "configuration"):
        assert getattr(case, section) == getattr(alpha, section), section
    assert case.window.week_type_when_unstated is None
    assert case.window.site_buffer_days == alpha.window.site_buffer_days


def test_alpha_is_strict_about_week_type_and_record_only() -> None:
    alpha = load("alpha")
    assert alpha.window.week_type_when_unstated is None
    assert alpha.approvals.for_record_only_permits_release is False


def test_beta_differs_from_alpha() -> None:
    beta = load("beta")
    assert beta.approvals.for_record_only_permits_release is True
    assert beta.commercial.require_deposit is True
    assert beta.window.week_type_when_unstated is WeekType.CALENDAR
    assert beta.configuration.is_critical(PackageType.SWITCHBOARD, "finish", True) is False
    assert Role.PROJECT_MANAGER in beta.approvals.roles_for(PackageType.GENERATOR, ofci=False)


def test_gamma_requires_owner_approval_everywhere() -> None:
    gamma = load("gamma")
    for package_type in PackageType:
        assert Role.OWNER_REPRESENTATIVE in gamma.approvals.roles_for(package_type, ofci=False)


def test_policy_citation_points_into_the_example_file() -> None:
    evidence = load("alpha").cite("window.site_buffer_days", "site_buffer_days: 14")
    assert evidence.source is not None
    assert evidence.source.startswith("policies/alpha.yaml:")
