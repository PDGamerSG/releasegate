"""R10 holds a package whose latest supplier quote does not state its lead-time basis."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from releasegate_core.enums import ClockBasis, Role, RuleStatus, WeekType
from releasegate_core.records import Quote

from .test_controlling import g
from .test_r7_r10 import EVERYTHING, r10, r10_results

QUESTION = "For quote Q-7731, which event starts the 30-36 week clock?"


def quote(
    doc: str = "quote-q-7731",
    *,
    tag: str | None = "SWGR-A",
    day: date | None = date(2026, 6, 1),
    basis: ClockBasis | None = ClockBasis.FROM_RELEASE,
    weeks: WeekType | None = WeekType.CALENDAR,
    ambiguities: list[str] | None = None,
) -> Quote:
    fields: dict[str, Any] = {
        "doc_id": doc,
        "quote_number": g("Q-7731", "Q-7731", doc),
        "supplier_name": g("Rowanbrae Energy Apparatus", "Rowanbrae Energy Apparatus", doc),
        "lead_time_min_weeks": g(Decimal(30), "30", doc),
        "lead_time_max_weeks": g(Decimal(36), "36", doc),
        "ambiguities": ambiguities or [],
        "supplier_question": QUESTION,
    }
    if tag is not None:
        fields["package_tag"] = g(tag, tag, doc)
    if day is not None:
        fields["quote_date"] = g(day, day.isoformat(), doc)
    if basis is not None:
        fields["clock_basis"] = g(basis, "after release to manufacture", doc)
    if weeks is not None:
        fields["week_type"] = g(weeks, "calendar weeks", doc)
    return Quote(**fields)


def test_a_quote_that_states_its_basis_is_a_cited_prerequisite() -> None:
    (result,) = r10_results(quotes=[quote()])
    assert (result.status, result.code) == (RuleStatus.PASS, "R10.complete")
    assert result.inputs["present"] == EVERYTHING + ",lead_time_basis"
    assert "quote-q-7731" in {e.doc_id for e in result.evidence}


def test_no_quote_on_file_is_left_to_the_release_window() -> None:
    assert r10() == [(RuleStatus.PASS, "R10.complete")]


@pytest.mark.parametrize(
    "changes",
    [
        {"basis": None},
        {"basis": ClockBasis.UNSTATED},
        {"weeks": None},
        {"weeks": WeekType.UNSTATED},
        {"ambiguities": ["'30-36 weeks' does not say what starts the clock"]},
    ],
)
def test_an_unstated_basis_holds_the_package_for_the_supplier(changes: dict[str, Any]) -> None:
    (result,) = r10_results(quotes=[quote(**changes)])
    assert (result.status, result.code) == (
        RuleStatus.UNRESOLVED,
        "R10.lead_time_basis_unstated",
    )
    assert result.handoff is not None
    assert result.handoff.role is Role.SUPPLIER
    assert result.handoff.question == QUESTION
    assert "Q-7731" in result.detail


def test_only_the_latest_quote_for_the_package_counts() -> None:
    older = quote("quote-old", day=date(2026, 3, 1), basis=None)
    other = quote("quote-other", tag="XFMR-2", basis=None)
    later = quote("quote-later", day=date(2027, 1, 5), basis=None)  # after as_of
    assert r10(quotes=[older, other, later, quote()]) == [(RuleStatus.PASS, "R10.complete")]


def test_two_latest_quotes_must_both_state_the_basis() -> None:
    results = r10(quotes=[quote(), quote("quote-twin", basis=None)])
    assert results == [(RuleStatus.UNRESOLVED, "R10.lead_time_basis_unstated")]
