"""Revision ordering: labels, explicit links and dates, never guessed."""

from __future__ import annotations

from datetime import date, timedelta
from random import Random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from releasegate_rules.revisions import (
    OrderBasis,
    RevisionKey,
    normalize_label,
    order_revisions,
    same_revision,
)

from .conftest import cite


@pytest.mark.parametrize(
    ("printed", "normal"),
    [
        ("3", "3"),
        ("Rev 03", "3"),
        ("REV. 3", "3"),
        ("Revision 12", "12"),
        ("R2", "2"),
        ("b", "B"),
        ("Rev B", "B"),
        ("rev: aa", "AA"),
        ("#4", "4"),
    ],
)
def test_labels_normalize(printed: str, normal: str) -> None:
    assert normalize_label(printed) == normal


@pytest.mark.parametrize("printed", ["", "Issued for construction", "B2", "ABC", "3.1"])
def test_non_labels_do_not_normalize(printed: str) -> None:
    assert normalize_label(printed) is None


def test_same_revision_compares_normal_forms() -> None:
    assert same_revision("Rev. B", "b")
    assert not same_revision("Rev B", "C")
    assert same_revision("Issued for review", "issued  for review")


def test_letters_order_by_length_then_alphabet() -> None:
    keys = [
        RevisionKey(index=i, label=label, evidence=cite(label))
        for i, label in enumerate(["AA", "Z", "B"])
    ]
    assert order_revisions(keys).order == (2, 1, 0)


def test_explicit_cycle_is_not_a_chain() -> None:
    keys = [
        RevisionKey(index=0, label="1", evidence=cite("1"), supersedes="2"),
        RevisionKey(index=1, label="2", evidence=cite("2"), supersedes="1"),
    ]
    result = order_revisions(keys)
    assert result.basis is OrderBasis.REVISION_LABELS
    assert result.order == (0, 1)


@given(
    count=st.integers(min_value=2, max_value=12),
    permutation=st.randoms(use_true_random=False),
)
def test_numeric_chains_order_whatever_the_input_order(count: int, permutation: Random) -> None:
    start = date(2026, 1, 1)
    keys = [
        RevisionKey(
            index=i,
            label=f"Rev {i}",
            evidence=cite(f"Rev {i}"),
            revision_date=start + timedelta(days=7 * i),
        )
        for i in range(count)
    ]
    shuffled = list(keys)
    permutation.shuffle(shuffled)
    result = order_revisions(shuffled)
    assert result.settled
    assert result.order == tuple(range(count))
