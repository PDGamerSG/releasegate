"""Canonical JSON and hashing of decision inputs.

A verdict stores the hash of the exact inputs it was computed from. Canonical JSON (sorted
keys, no insignificant whitespace, explicit encodings for decimals, dates and enums) makes
that hash independent of dict order or formatting. Sets, including the set fields of a
model, are written sorted: their iteration order depends on the process's hash seed, so
the same inputs would otherwise hash differently from one run to the next.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel
from pydantic_core import to_jsonable_python


def _model(value: Any) -> Any:
    """A model dump as JSON values, like ``mode="json"``, but with every set sorted."""
    if isinstance(value, dict):
        return {k: _model(v) for k, v in value.items()}  # pyright: ignore[reportUnknownVariableType]
    if isinstance(value, list | tuple):
        return [_model(v) for v in value]  # pyright: ignore[reportUnknownVariableType]
    if isinstance(value, frozenset | set):
        items: list[Any] = [_model(v) for v in value]  # pyright: ignore[reportUnknownVariableType]
        return sorted(items, key=_sort_key)
    if isinstance(value, BaseModel):
        return _model(value.model_dump(mode="python", by_alias=True))
    return to_jsonable_python(value)


def _encode(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return _model(value)
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("snapshots only hold timezone-aware datetimes")
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, frozenset | set):
        items: list[Any] = list(value)  # pyright: ignore[reportUnknownArgumentType]
        return sorted(items, key=_sort_key)
    raise TypeError(f"cannot encode {type(value).__name__} in a snapshot")


def _sort_key(item: Any) -> str:
    return json.dumps(item, default=_encode, sort_keys=True)


def canonical_json(value: Any) -> str:
    return json.dumps(
        value, default=_encode, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def snapshot_hash(value: Any) -> str:
    """sha256 hex digest of the canonical JSON of ``value``."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
