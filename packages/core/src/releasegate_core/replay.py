"""Replay a stored decision from its input snapshot and check that it is identical.

Only fields that legitimately differ between two runs of the same decision are ignored:
the run id, wall-clock timing and model usage (a replay is served from cache). Everything
else, including every finding, citation and hand-off, must match exactly.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict

from releasegate_core.envelope import Envelope
from releasegate_core.snapshot import snapshot_hash

VOLATILE_FIELDS = frozenset({"run_id", "timing_ms", "model_usage"})

type Decide = Callable[[dict[str, Any]], Envelope]
"""A pure decision function: the same snapshot must always give the same envelope."""


class ReplayResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    snapshot_intact: bool
    """The stored snapshot still hashes to the stored hash."""
    identical: bool
    """The replayed envelope equals the stored one, ignoring volatile fields."""
    differences: list[str]


def comparable(envelope: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in envelope.items() if key not in VOLATILE_FIELDS}


def _diff(stored: dict[str, Any], replayed: dict[str, Any]) -> list[str]:
    keys = sorted(set(stored) | set(replayed))
    return [
        f"{key}: stored {stored.get(key)!r} != replayed {replayed.get(key)!r}"
        for key in keys
        if stored.get(key) != replayed.get(key)
    ]


def replay(
    snapshot: dict[str, Any],
    stored_hash: str,
    stored_envelope: dict[str, Any],
    decide: Decide,
) -> ReplayResult:
    intact = snapshot_hash(snapshot) == stored_hash
    replayed = decide(snapshot).model_dump(mode="json", by_alias=True)
    differences = _diff(comparable(stored_envelope), comparable(replayed))
    if not intact:
        differences.insert(0, "input snapshot no longer matches its stored hash")
    return ReplayResult(
        snapshot_intact=intact,
        identical=intact and not differences,
        differences=differences,
    )
