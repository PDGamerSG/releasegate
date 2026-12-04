from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from releasegate_synth.denylist import is_real
from releasegate_synth.registry import World
from releasegate_synth.world import DEFAULT_SEED, generate_world, main, world_fingerprint

DEFAULT_WORLD_FINGERPRINT = "f87233b85679b3eec01f2499c10fc180de81eb52bfe491fbf60deef7d2c0db2d"
"""Pinned so that a change to the generator that reshuffles the committed projects is
noticed. Update it only together with regenerating ``data/synthetic``."""


def test_same_seed_gives_the_same_world() -> None:
    first = generate_world(7)
    second = generate_world(7)
    assert first == second
    assert first.model_dump_json() == second.model_dump_json()
    assert world_fingerprint(first) == world_fingerprint(second)


def test_different_seeds_give_different_worlds() -> None:
    fingerprints = {world_fingerprint(generate_world(seed)) for seed in range(10)}
    assert len(fingerprints) == 10


def test_default_seed_world_is_pinned() -> None:
    assert world_fingerprint(generate_world()) == DEFAULT_WORLD_FINGERPRINT


def test_generation_does_not_touch_the_global_random_state() -> None:
    import random

    random.seed(99)
    expected = random.random()
    random.seed(99)
    generate_world(3)
    assert random.random() == expected


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(min_value=0, max_value=2**32 - 1))
def test_every_world_is_synthetic_and_fictional(seed: int) -> None:
    world = generate_world(seed)
    assert world.synthetic
    entities = [*world.organizations, *world.people, *world.projects]
    assert all(entity.synthetic for entity in entities)
    names = world.names()
    assert len(set(names)) == len(names)
    assert not any(is_real(name) for name in names)
    assert all(p.email.endswith(".example") for p in world.people)


def test_cli_writes_the_world_as_json(tmp_path: Path) -> None:
    out = tmp_path / "world.json"
    assert main(["--seed", str(DEFAULT_SEED), "--out", str(out)]) == 0
    loaded = World.model_validate(json.loads(out.read_text(encoding="utf-8")))
    assert world_fingerprint(loaded) == DEFAULT_WORLD_FINGERPRINT


def test_cli_prints_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--seed", "5", "--manufacturers", "2"]) == 0
    world = World.model_validate_json(capsys.readouterr().out)
    assert world.seed == 5
    assert len(world.manufacturers()) == 2
