from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from releasegate_core.enums import PackageType, Role, WeekType
from releasegate_core.policy import Policy


def minimal(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema": "releasegate-policy/1",
        "project_id": "ALPHA",
        "project_name": "Project Alpha (synthetic)",
        "synthetic": True,
        "timezone": "Asia/Kolkata",
        "window": {
            "site_buffer_days": 14,
            "review_cycle_days": 10,
            "factory_calendar": {"name": "factory", "holidays": ["2026-12-25"]},
            "site_calendar": {"name": "site"},
        },
    }
    data.update(overrides)
    return data


def test_minimal_policy_uses_safe_defaults() -> None:
    policy = Policy.model_validate(minimal())
    assert policy.approvals.for_record_only_permits_release is False
    assert policy.notes.unknown_category_blocks is True
    assert policy.window.week_type_when_unstated is None
    assert policy.window.default_transit_days is None
    assert policy.commercial.require_deposit is False
    assert policy.window.factory_calendar.holidays == frozenset({date(2026, 12, 25)})
    assert policy.zone.key == "Asia/Kolkata"


def test_required_roles_depend_on_ofci_and_type() -> None:
    policy = Policy.model_validate(
        minimal(
            approvals={
                "required_roles": ["engineer_of_record"],
                "required_roles_by_type": {"generator": ["engineer_of_record", "project_manager"]},
            }
        )
    )
    approvals = policy.approvals
    assert approvals.roles_for(PackageType.SWITCHGEAR, ofci=False) == [Role.ENGINEER_OF_RECORD]
    assert approvals.roles_for(PackageType.GENERATOR, ofci=False) == [
        Role.ENGINEER_OF_RECORD,
        Role.PROJECT_MANAGER,
    ]
    assert Role.OWNER_REPRESENTATIVE in approvals.roles_for(PackageType.SWITCHGEAR, ofci=True)


def test_critical_override_beats_catalog_default() -> None:
    policy = Policy.model_validate(
        minimal(configuration={"critical_overrides": {"switchgear": {"finish": False}}})
    )
    assert policy.configuration.is_critical(PackageType.SWITCHGEAR, "finish", True) is False
    assert policy.configuration.is_critical(PackageType.SWITCHGEAR, "metering", True) is True
    assert policy.configuration.is_critical(PackageType.UPS, "finish", True) is True


def test_cost_of_delay_package_override() -> None:
    policy = Policy.model_validate(
        minimal(priority={"cost_of_delay_per_day_usd": 1000, "by_package_usd": {"SWGR-A": 25000}})
    )
    assert policy.priority.cost_of_delay("SWGR-A") == Decimal(25000)
    assert policy.priority.cost_of_delay("UPS-1") == Decimal(1000)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"timezone": "Mars/Olympus"}, "time zone"),
        ({"schema": "releasegate-policy/0"}, "schema"),
        ({"project_id": "alpha"}, "project_id"),
        ({"surprise": True}, "Extra inputs"),
        ({"precedence": ["contract", "contract"]}, "twice"),
        ({"notes": {"unknown_category_blocks": False}}, "unknown_category_blocks"),
        (
            {"notes": {"categories": {"blocking": ["rating"], "non_blocking": ["rating"]}}},
            "both blocking and non-blocking",
        ),
        ({"approvals": {"required_roles": []}}, "required_roles"),
        ({"approvals": {"required_roles": ["wizard"]}}, "required_roles"),
    ],
)
def test_invalid_policies_are_rejected(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Policy.model_validate(minimal(**overrides))


@pytest.mark.parametrize(
    ("window_override", "message"),
    [
        ({"site_buffer_days": -1}, "site_buffer_days"),
        ({"week_type_when_unstated": "unstated"}, "calendar, working, or null"),
        ({"factory_calendar": {"name": "f", "workdays": []}}, "at least one working day"),
        ({"factory_calendar": {"name": "f", "workdays": [7]}}, "workdays"),
        ({"buffer_typo_days": 3}, "Extra inputs"),
    ],
)
def test_invalid_window_settings_are_rejected(
    window_override: dict[str, Any], message: str
) -> None:
    data = minimal()
    data["window"] = {**data["window"], **window_override}
    with pytest.raises(ValidationError, match=message):
        Policy.model_validate(data)


def test_week_type_assumption_can_be_opted_into() -> None:
    data = minimal()
    data["window"] = {**data["window"], "week_type_when_unstated": "calendar"}
    assert Policy.model_validate(data).window.week_type_when_unstated is WeekType.CALENDAR
