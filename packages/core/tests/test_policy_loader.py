from pathlib import Path
from textwrap import dedent

import pytest

from releasegate_core.enums import EvidenceKind
from releasegate_core.policy import PolicyError, load_policy
from releasegate_core.yaml_loader import YamlLoadError, load_yaml

POLICY = """\
schema: releasegate-policy/1
project_id: ALPHA
project_name: Project Alpha (synthetic)
synthetic: true
timezone: Asia/Kolkata
window:
  site_buffer_days: 14
  review_cycle_days: 10
  default_transit_days: 7
  factory_calendar:
    name: factory
  site_calendar:
    name: site
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "policies" / "alpha.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(dedent(text))
    return path


def test_policy_loads_with_relative_source(tmp_path: Path) -> None:
    policy = load_policy(write(tmp_path, POLICY), relative_to=tmp_path)
    assert policy.source == "policies/alpha.yaml"
    assert policy.window.site_buffer_days == 14


def test_error_names_file_and_line(tmp_path: Path) -> None:
    path = write(tmp_path, POLICY.replace("site_buffer_days: 14", "site_buffer_days: -3"))
    with pytest.raises(PolicyError) as info:
        load_policy(path)
    message = str(info.value)
    assert f"{path}:7: window.site_buffer_days" in message
    assert "greater than or equal to 0" in message


def test_unknown_key_error_points_at_its_line(tmp_path: Path) -> None:
    path = write(tmp_path, POLICY + "notes:\n  closure_rolez: [engineer_of_record]\n")
    with pytest.raises(PolicyError, match=r"alpha\.yaml:15: notes\.closure_rolez"):
        load_policy(path)


def test_yaml_syntax_error_names_line(tmp_path: Path) -> None:
    path = write(tmp_path, POLICY + "window: [unclosed\n")
    with pytest.raises(PolicyError, match=r"alpha\.yaml:\d+: invalid YAML"):
        load_policy(path)


def test_missing_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(PolicyError, match="cannot read file"):
        load_policy(tmp_path / "nope.yaml")


def test_policy_citation_carries_file_and_line(tmp_path: Path) -> None:
    policy = load_policy(write(tmp_path, POLICY), relative_to=tmp_path)
    evidence = policy.cite(
        "window.default_transit_days", "default_transit_days: 7", assumption=True
    )
    assert evidence.kind is EvidenceKind.ASSUMPTION
    assert evidence.source == "policies/alpha.yaml:9 window.default_transit_days"
    plain = policy.cite("window.site_buffer_days", "site_buffer_days: 14")
    assert plain.kind is EvidenceKind.POLICY


def test_line_index_falls_back_to_nearest_ancestor(tmp_path: Path) -> None:
    _, index = load_yaml(write(tmp_path, POLICY))
    assert index.line_for(("window", "factory_calendar", "holidays", 3)) == 10
    assert index.line_for(()) == 1


def test_load_yaml_rejects_unreadable_yaml(tmp_path: Path) -> None:
    with pytest.raises(YamlLoadError):
        load_yaml(write(tmp_path, "a: [b"))
