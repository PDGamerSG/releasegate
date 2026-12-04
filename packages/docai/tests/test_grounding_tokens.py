"""Token rules behind the grounding guard."""

from __future__ import annotations

import pytest

from releasegate_docai.grounding.tokens import comparable, tokenize


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("3200A", "3200 A"),
        ("3,200 A", "3200 A"),
        ("480Y/277V", "480Y/277 V"),
        ("26–23–00", "26-23-00"),  # noqa: RUF001
        ("APPROVED AS NOTED", "approved  as\nnoted"),
        ("soft­hyphen", "softhyphen"),
    ],
)
def test_equal_comparison_forms(left: str, right: str) -> None:
    assert comparable(left) == comparable(right)


@pytest.mark.parametrize(
    ("left", "right"),
    [("3200", "32000"), ("3200", "3200.0"), ("26 23 00", "262300"), ("1,2", "12")],
)
def test_different_numbers_stay_different(left: str, right: str) -> None:
    assert comparable(left) != comparable(right)


def test_segments_open_and_close_at_layout_punctuation_only() -> None:
    tokens = tokenize("Rev.3 SWGR-A")
    edges = [(t.text, t.segment_start, t.segment_end) for t in tokens]
    assert edges == [
        ("rev", True, True),
        ("3", True, True),
        ("swgr", True, False),
        ("-", False, False),
        ("a", False, True),
    ]


def test_offsets_point_into_the_source() -> None:
    text = "Bus: 3,200 A"
    for token in tokenize(text):
        assert text[token.start : token.end].replace(",", "").casefold() == token.text
