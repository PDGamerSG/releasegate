"""Small builders for rule-framework tests. Every record here is synthetic."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from releasegate_core.enums import PackageType
from releasegate_core.evidence import Evidence
from releasegate_core.policy import Policy
from releasegate_core.records import PackageRecords
from releasegate_rules.context import RuleContext

AS_OF = datetime(2026, 12, 4, 4, 30, tzinfo=UTC)


def cite(quote: str, *, doc_id: str = "po-alpha-1001-r3", page: int = 1) -> Evidence:
    """A document citation on a synthetic PO page."""
    sha256 = hashlib.sha256(doc_id.encode()).hexdigest()
    return Evidence(doc_id=doc_id, sha256=sha256, page=page, quote=quote)


def policy_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema": "releasegate-policy/1",
        "project_id": "ALPHA",
        "project_name": "Project Alpha (synthetic)",
        "synthetic": True,
        "timezone": "Asia/Kolkata",
        "window": {
            "site_buffer_days": 14,
            "review_cycle_days": 14,
            "factory_calendar": {"name": "factory"},
            "site_calendar": {"name": "site"},
        },
    }
    data.update(overrides)
    return data


def make_policy(**overrides: Any) -> Policy:
    return Policy.model_validate(policy_data(**overrides))


def make_records(**overrides: Any) -> PackageRecords:
    data: dict[str, Any] = {
        "project_id": "ALPHA",
        "package_id": "SWGR-A",
        "package_type": PackageType.SWITCHGEAR,
        "as_of": AS_OF,
        "synthetic_data": True,
    }
    data.update(overrides)
    return PackageRecords.model_validate(data)


def make_context(policy: Policy | None = None, **record_overrides: Any) -> RuleContext:
    return RuleContext(
        records=make_records(**record_overrides),
        policy=policy if policy is not None else make_policy(),
    )
