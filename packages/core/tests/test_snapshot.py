import os
import subprocess
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from releasegate_core.enums import DecisionStatus
from releasegate_core.snapshot import canonical_json, snapshot_hash
from releasegate_core.units import BaseUnit, Quantity


def test_key_order_does_not_change_the_hash() -> None:
    assert snapshot_hash({"a": 1, "b": [1, 2]}) == snapshot_hash({"b": [1, 2], "a": 1})


def test_value_changes_change_the_hash() -> None:
    assert snapshot_hash({"frame": "3200 A"}) != snapshot_hash({"frame": "4000 A"})


def test_encodes_domain_types() -> None:
    text = canonical_json(
        {
            "as_of": datetime(2026, 12, 4, 4, 30, tzinfo=UTC),
            "ros": date(2027, 6, 1),
            "status": DecisionStatus.BLOCKED,
            "limit": Decimal("250000.00"),
            "q": Quantity(value=Decimal(4000), unit=BaseUnit.AMPERE),
            "roles": frozenset({"b", "a"}),
        }
    )
    assert '"limit":"250000"' in text
    assert '"status":"blocked"' in text
    assert '"roles":["a","b"]' in text
    assert '"ros":"2027-06-01"' in text


def test_equal_decimals_hash_equally() -> None:
    assert snapshot_hash({"v": Decimal("13800.0")}) == snapshot_hash({"v": Decimal("13800")})


def test_naive_datetimes_are_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        canonical_json({"as_of": datetime(2026, 12, 4)})


def test_unknown_types_are_rejected() -> None:
    with pytest.raises(TypeError, match="cannot encode"):
        canonical_json({"x": object()})


@given(st.dictionaries(st.text(max_size=8), st.integers() | st.text(max_size=8), max_size=8))
def test_hash_is_deterministic(data: dict[str, int | str]) -> None:
    reordered = dict(reversed(list(data.items())))
    assert snapshot_hash(data) == snapshot_hash(reordered)
    assert len(snapshot_hash(data)) == 64


def test_a_models_set_fields_hash_the_same_under_every_hash_seed() -> None:
    # Set iteration order follows the process's hash seed; the hash must not.
    root = Path(__file__).resolve().parents[3]
    script = (
        "from pathlib import Path\n"
        "from releasegate_core.policy import load_policy\n"
        "from releasegate_core.snapshot import snapshot_hash\n"
        f"p = load_policy(Path({str(root / 'policies' / 'alpha.yaml')!r}))\n"
        "print(snapshot_hash({'policy': p}))\n"
    )
    hashes = {
        subprocess.run(
            [sys.executable, "-c", script],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        for seed in ("1", "2", "3", "4")
    }
    assert len(hashes) == 1
