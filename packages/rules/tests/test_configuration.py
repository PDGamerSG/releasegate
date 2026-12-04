"""match_configuration: the controlling PO against the approved submittal. Synthetic."""

from __future__ import annotations

from datetime import date

import pytest

from releasegate_core.enums import PackageType
from releasegate_core.records import PoLine
from releasegate_rules.configuration import AttributeStatus, ChangeKind, MatchOutcome

from .configuration_records import (
    APPROVED,
    BASE,
    attrs,
    po,
    run,
    stamp,
    status_of,
    sub,
    swgr_a_chain,
    with_,
)
from .conftest import make_policy

# --- comparison modes -----------------------------------------------------------------


def test_identical_configuration_matches() -> None:
    result = run([po("0", date(2026, 5, 4), BASE)])
    assert result.outcome is MatchOutcome.MATCH
    assert {c.key for c in result.compared} >= {"main_bus_ampacity", "system_voltage"}
    assert not result.changes_after_approval


@pytest.mark.parametrize(
    ("key", "po_text", "sub_text", "expected"),
    [
        ("main_bus_ampacity", "4000 A", "4,000A", AttributeStatus.MATCH),
        ("main_bus_ampacity", "4000 A", "3200 A", AttributeStatus.MISMATCH),
        ("main_breaker_frame", "4000AF", "Main 4000AF/4000AT", AttributeStatus.MATCH),
        ("interrupting_rating", "65 kAIC", "100 kAIC", AttributeStatus.MATCH),
        ("interrupting_rating", "65 kAIC", "42 kAIC", AttributeStatus.MISMATCH),
        ("interrupting_rating", "65 kAIC", "65,000 A interrupting", AttributeStatus.MATCH),
        ("ul_standard", "UL 1558", "UL1558", AttributeStatus.MATCH),
        ("ul_standard", "UL 1558", "UL 1558, UL 891", AttributeStatus.MISMATCH),
        ("system_voltage", "480 V", "480Y/277V", AttributeStatus.MATCH),
        ("system_voltage", "480Y/277V", "480 V", AttributeStatus.REVIEW),
        ("system_voltage", "480Y/277V", "208Y/120V", AttributeStatus.MISMATCH),
        (
            "section_layout",
            "Incoming main, four distribution sections",
            "four distribution sections, incoming main",
            AttributeStatus.MATCH,
        ),
        (
            "section_layout",
            "Incoming main, four distribution sections",
            "Incoming main, three distribution sections, one tie",
            AttributeStatus.REVIEW,
        ),
    ],
)
def test_comparison_modes(key: str, po_text: str, sub_text: str, expected: AttributeStatus) -> None:
    result = run(
        [po("0", date(2026, 5, 4), with_(BASE, **{key: po_text}))],
        [sub("B", date(2026, 7, 27), with_(BASE, **{key: sub_text}))],
    )
    assert status_of(result, key) is expected


def test_impedance_within_and_outside_tolerance() -> None:
    def impedance(offered: str) -> AttributeStatus:
        result = run(
            [po("0", date(2026, 5, 4), {"impedance": "5.75 %Z", "kva_rating": "2500 kVA"})],
            [sub("B", date(2026, 7, 27), {"impedance": offered, "kva_rating": "2500 kVA"})],
            package_type=PackageType.TRANSFORMER,
        )
        return status_of(result, "impedance")

    assert impedance("5.9 %Z") is AttributeStatus.MATCH  # 2.6 % off, tolerance 7.5 %
    assert impedance("6.5 %Z") is AttributeStatus.MISMATCH  # 13 % off


def test_a_rating_of_the_wrong_kind_is_unreadable_not_a_match() -> None:
    result = run(
        [po("0", date(2026, 5, 4), BASE)],
        [sub("B", date(2026, 7, 27), with_(BASE, interrupting_rating="65 kA SCCR"))],
    )
    comparison = next(c for c in result.comparisons if c.key == "interrupting_rating")
    assert comparison.status is AttributeStatus.UNREADABLE
    assert comparison.submittal.problem is not None
    assert result.outcome is MatchOutcome.UNRESOLVED


def test_po_lines_stating_two_values_are_unreadable() -> None:
    revision = po("0", date(2026, 5, 4), BASE)
    doc = revision.doc_id
    lines = [
        PoLine(line_number=1, attributes=attrs(doc, {"main_bus_ampacity": "3200 A"})),
        PoLine(line_number=2, attributes=attrs(doc, {"main_bus_ampacity": "4000 A"})),
    ]
    result = run([revision.model_copy(update={"lines": lines})])
    comparison = next(c for c in result.comparisons if c.key == "main_bus_ampacity")
    assert comparison.status is AttributeStatus.UNREADABLE
    assert comparison.po.problem is not None
    assert "twice" in comparison.po.problem


# --- missing values -------------------------------------------------------------------


def test_attribute_missing_from_the_submittal_is_unresolved() -> None:
    result = run(
        [po("0", date(2026, 5, 4), BASE)],
        [sub("B", date(2026, 7, 27), with_(BASE, main_bus_ampacity=None))],
    )
    assert status_of(result, "main_bus_ampacity") is AttributeStatus.MISSING
    assert result.outcome is MatchOutcome.UNRESOLVED


def test_attribute_missing_from_the_po_is_unresolved() -> None:
    result = run([po("0", date(2026, 5, 4), with_(BASE, main_bus_ampacity=None))])
    assert status_of(result, "main_bus_ampacity") is AttributeStatus.MISSING
    assert result.outcome is MatchOutcome.UNRESOLVED


def test_attribute_neither_side_states_sets_no_requirement() -> None:
    result = run([po("0", date(2026, 5, 4), BASE)])
    assert status_of(result, "finish") is AttributeStatus.NOT_STATED
    assert result.outcome is MatchOutcome.MATCH


def test_nothing_stated_on_both_sides_never_matches() -> None:
    result = run(
        [po("0", date(2026, 5, 4), {"ship_to": "Gate 3"})],
        [sub("B", date(2026, 7, 27), {"documentation": "Three sets"})],
    )
    assert not result.compared
    assert result.outcome is MatchOutcome.UNRESOLVED


def test_an_attribute_the_controlling_revision_drops_is_missing_not_carried_forward() -> None:
    result = run(
        [
            po("0", date(2026, 5, 4), BASE),
            po("1", date(2026, 6, 15), with_(BASE, main_bus_ampacity=None)),
        ],
        [sub("B", date(2026, 7, 27), with_(BASE, main_bus_ampacity=None))],
    )
    comparison = next(c for c in result.comparisons if c.key == "main_bus_ampacity")
    assert comparison.status is AttributeStatus.MISSING
    assert "PO Rev 0 stated 3200 A" in comparison.detail


def test_a_value_dropped_two_revisions_ago_is_still_missing() -> None:
    dropped = with_(BASE, main_bus_ampacity=None)
    result = run(
        [
            po("0", date(2026, 5, 4), BASE),
            po("1", date(2026, 6, 15), dropped),
            po("2", date(2026, 7, 1), dropped),
        ],
        [sub("B", date(2026, 7, 27), dropped)],
    )
    comparison = next(c for c in result.comparisons if c.key == "main_bus_ampacity")
    assert comparison.status is AttributeStatus.MISSING
    assert "PO Rev 0 stated 3200 A, but controlling Rev 2" in comparison.detail


def test_without_an_approved_submittal_nothing_is_compared() -> None:
    result = run([po("0", date(2026, 5, 4), BASE)], stamps=[])
    assert result.submittal is None
    assert result.outcome is MatchOutcome.UNRESOLVED
    assert result.problems


# --- changes after approval -----------------------------------------------------------


def test_critical_change_after_approval_is_a_mismatch() -> None:
    result = run(swgr_a_chain())
    assert result.outcome is MatchOutcome.MISMATCH
    assert result.approval_date == APPROVED
    assert result.po_at_approval is not None
    assert result.po_at_approval.revision == "2"
    assert result.changes_checked
    assert {c.key for c in result.critical_mismatches} == {
        "main_bus_ampacity",
        "main_breaker_frame",
        "main_breaker_trip",
    }
    blocking = {c.key: c for c in result.blocking_changes}
    assert set(blocking) == {"main_bus_ampacity", "main_breaker_frame", "main_breaker_trip"}
    assert blocking["main_bus_ampacity"].kind is ChangeKind.CHANGED
    assert "3200 A to 4000 A" in blocking["main_bus_ampacity"].detail


def test_non_critical_change_after_approval_is_only_noted() -> None:
    """Adversarial case 2: only the delivery point changes after approval."""
    result = run(
        [
            po("0", date(2026, 5, 4), BASE),
            po("1", date(2026, 9, 1), with_(BASE, ship_to="UPS room 2.06, level 2")),
        ]
    )
    assert result.outcome is MatchOutcome.MATCH
    [change] = result.changes_after_approval
    assert change.key == "ship_to"
    assert not change.release_critical
    assert not change.blocking


def test_policy_can_make_a_change_release_critical() -> None:
    policy = make_policy(configuration={"critical_overrides": {"switchgear": {"ship_to": True}}})
    result = run(
        [
            po("0", date(2026, 5, 4), BASE),
            po("1", date(2026, 9, 1), with_(BASE, ship_to="Gate 7")),
        ],
        policy=policy,
    )
    assert result.outcome is MatchOutcome.MISMATCH
    assert [c.key for c in result.blocking_changes] == ["ship_to"]


def test_critical_attribute_added_after_approval_that_the_submittal_omits_fails() -> None:
    result = run(
        [
            po("0", date(2026, 5, 4), with_(BASE, interrupting_rating=None)),
            po("1", date(2026, 9, 1), BASE),
        ],
        [sub("B", date(2026, 7, 27), with_(BASE, interrupting_rating=None))],
    )
    assert status_of(result, "interrupting_rating") is AttributeStatus.MISSING
    [change] = result.blocking_changes
    assert change.kind is ChangeKind.ADDED
    assert result.outcome is MatchOutcome.MISMATCH


def test_change_the_approved_submittal_already_shows_is_covered() -> None:
    result = run(
        [
            po("0", date(2026, 5, 4), BASE),
            po("1", date(2026, 9, 1), with_(BASE, main_bus_ampacity="4000 A")),
        ],
        [sub("B", date(2026, 7, 27), with_(BASE, main_bus_ampacity="4000 A"))],
    )
    [change] = result.changes_after_approval
    assert change.covered
    assert not change.blocking
    assert result.outcome is MatchOutcome.MATCH


def test_revision_dated_on_the_approval_day_was_in_effect_at_approval() -> None:
    result = run(
        [
            po("0", date(2026, 5, 4), BASE),
            po("1", APPROVED, with_(BASE, ship_to="Gate 7")),
        ]
    )
    assert result.po_at_approval is not None
    assert result.po_at_approval.revision == "1"
    assert not result.changes_after_approval


def test_unsigned_revision_was_not_in_effect_at_approval() -> None:
    result = run(
        [
            po("0", date(2026, 5, 4), BASE),
            po("1", date(2026, 8, 1), with_(BASE, main_bus_ampacity="4000 A"), executed=False),
            po("2", date(2026, 9, 1), with_(BASE, main_bus_ampacity="4000 A")),
        ]
    )
    assert result.po_at_approval is not None
    assert result.po_at_approval.revision == "0"
    assert [c.key for c in result.blocking_changes] == ["main_bus_ampacity"]


def test_without_a_stamp_date_changes_are_not_checked_but_values_still_are() -> None:
    result = run(swgr_a_chain(), stamps=[stamp("B", None)])
    assert result.approval_date is None
    assert not result.changes_checked
    assert any("no stamp date" in p for p in result.problems)
    assert result.outcome is MatchOutcome.MISMATCH
    assert not result.changes_after_approval
