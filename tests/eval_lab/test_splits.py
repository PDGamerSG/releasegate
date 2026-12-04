from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from eval.splits import SplitManifest, load_splits

ROOT = Path(__file__).resolve().parents[2]


def test_every_rendered_project_is_in_exactly_one_split() -> None:
    splits = load_splits()
    rendered = sorted(p.parent.name for p in (ROOT / "data" / "synthetic").glob("*/manifest.json"))
    assigned = sorted(p for s in splits.splits for p in s.projects)
    assert assigned == rendered


def test_the_held_out_split_is_sealed_from_rules_authors() -> None:
    splits = load_splits()
    held_out = next(s for s in splits.splits if s.name == "held_out")
    assert held_out.independent_authors
    assert not any(s.independent_authors for s in splits.splits if s.name != "held_out")
    assert splits.projects("dev") == ["ALPHA", "BETA", "DELTA"]
    assert splits.split_of("ZETA") == held_out
    assert splits.split_of("OMEGA") is None


def _manifest(splits: str) -> dict[str, object]:
    return {
        "schema": "releasegate-splits/1",
        "synthetic": True,
        "rules_authors": ["author-a"],
        "splits": yaml.safe_load(splits),
    }


def test_a_project_cannot_sit_in_two_splits() -> None:
    data = _manifest(
        "[{name: dev, purpose: x, projects: [ALPHA]},"
        " {name: held_out, purpose: y, projects: [ALPHA], independent_authors: true}]"
    )
    with pytest.raises(ValidationError, match="more than one split"):
        SplitManifest.model_validate(data)


def test_one_split_must_require_independent_authors() -> None:
    data = _manifest("[{name: dev, purpose: x, projects: [ALPHA]}]")
    with pytest.raises(ValidationError, match="independent authors"):
        SplitManifest.model_validate(data)
