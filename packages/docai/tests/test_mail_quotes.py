from __future__ import annotations

import pytest

from releasegate_docai.mail.html_text import html_to_text
from releasegate_docai.mail.quotes import new_spans


def _new(text: str) -> list[str]:
    return [text[a:b] for a, b in new_spans(text)]


def test_text_after_a_wrapped_reply_header_is_quoted() -> None:
    text = (
        "Sheet E-101 does not yet address comment 1. The comment remains open.\n"
        "\n"
        "On Thu, 20 Aug 2026 at 14:30, Nikhil Deverell <n.deverell@glenwarrick.example>\n"
        "wrote:\n"
        "> Please confirm comment 1 can be closed.\n"
    )
    assert _new(text) == ["Sheet E-101 does not yet address comment 1. The comment remains open."]


@pytest.mark.parametrize(
    "header",
    [
        "On Thu, 20 Aug 2026 at 14:30, Nikhil Deverell wrote:",
        "-----Original Message-----",
        "---------- Forwarded message ---------",
        "________________________________",
        "Begin forwarded message:",
    ],
)
def test_everything_below_a_reply_header_is_quoted(header: str) -> None:
    text = f"Approved for release.\n\n{header}\nComment 1 can be closed.\n"
    assert _new(text) == ["Approved for release."]


def test_an_outlook_header_block_starts_the_quote() -> None:
    text = (
        "Hold the release.\n"
        "From: Orla Ugarte <o.ugarte@varrowby.example>\n"
        "Sent: Tuesday, 1 December 2026 14:10\n"
        "Subject: Release SWGR-B\n"
        "Release approved.\n"
    )
    assert _new(text) == ["Hold the release."]


def test_a_from_line_alone_is_new_text() -> None:
    text = "From: the supplier's side, the trip unit is fine.\nPlease close comment 1."
    assert _new(text) == [text]


def test_interleaved_quotes_split_the_new_text() -> None:
    text = "See below.\n> Is comment 1 closed?\nYes, closed.\n> And comment 2?\nStill open."
    assert _new(text) == ["See below.", "Yes, closed.", "Still open."]


def test_a_signature_ends_the_new_text() -> None:
    text = "Release approved.\n\nRegards,\nBram\n\n-- \nSYNTHETIC MESSAGE, all names fictional."
    assert _new(text) == ["Release approved.\n\nRegards,\nBram"]


def test_a_sentence_starting_with_on_is_not_a_reply_header() -> None:
    text = "On reflection the comment stays open.\nPlease resubmit sheet E-101."
    assert _new(text) == [text]


def test_a_body_that_is_only_quoted_has_no_new_text() -> None:
    assert new_spans("> Release approved.\n> Bram") == []
    assert new_spans("") == []


def test_html_blockquotes_become_quoted_lines() -> None:
    html = (
        "<html><head><style>p {color: red}</style></head><body>"
        "<p>Comment 1 remains open.</p>"
        "<blockquote><p>Please close comment 1.</p>"
        "<blockquote><div>Original request</div></blockquote></blockquote>"
        "</body></html>"
    )
    text = html_to_text(html)
    assert text.splitlines() == [
        "Comment 1 remains open.",
        "> Please close comment 1.",
        "> > Original request",
    ]
    assert _new(text) == ["Comment 1 remains open."]


def test_html_line_breaks_and_entities_are_kept() -> None:
    text = html_to_text("<div>Release&nbsp;SWGR-B<br>valid to 2027-01-29 &amp; no later</div>")
    assert text.splitlines() == ["Release SWGR-B", "valid to 2027-01-29 & no later"]
