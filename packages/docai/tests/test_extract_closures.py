"""Note closures and keep-open replies from emails and letters (RG-037)."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from typing import Any

import pytest

from releasegate_core.enums import Role
from releasegate_core.records import ClosureSource, NoteClosure
from releasegate_docai.extract.closures import note_numbers, read_note_closures
from releasegate_docai.mail import parse_mail

from .conftest import DATA, ROOT, text_pdf

DEV = ("ALPHA", "BETA", "DELTA")


def _emails(project: str) -> list[dict[str, Any]]:
    labels = json.loads((ROOT / "data" / "labels" / f"{project}.json").read_text("utf-8"))
    return [
        document
        for scenario in labels["scenarios"]
        for document in scenario["documents"]
        if document["doc_type"] == "email" and not document.get("duplicate_of")
    ]


def _read(data: bytes, name: str = "reply.eml", **kwargs: Any) -> Any:
    return read_note_closures(
        data, doc_id="doc_x", sha256=hashlib.sha256(data).hexdigest(), file_name=name, **kwargs
    )


def email(
    body: str,
    *,
    subject: str = "Re: SWGR-A review comments",
    sender: str = "Bram Zielinski <b.zielinski@aldermoor.example>",
    sent: str = "Wed, 08 Jul 2026 16:45:00 +0530",
) -> bytes:
    return (
        f"Message-ID: <m1@aldermoor.example>\r\nDate: {sent}\r\nFrom: {sender}\r\n"
        f"To: Nikhil Deverell <n.deverell@glenwarrick.example>\r\nSubject: {subject}\r\n"
        'Content-Type: text/plain; charset="utf-8"\r\nMIME-Version: 1.0\r\n\r\n'
        f"{body}"
    ).encode()


SIGNED = "\n\nRegards,\nBram Zielinski\nEngineer of Record\n"


@pytest.mark.parametrize("project", DEV)
def test_synthetic_emails_give_exactly_the_printed_responses(project: str) -> None:
    for document in _emails(project):
        facts = document["facts"]
        result = _read((DATA / document["path"]).read_bytes(), document["path"])
        assert result.issues == [], (document["path"], result.issues)
        if facts.get("kind") != "note_closure":
            assert result.closures == [], document["path"]
            continue
        (closure,) = result.closures
        assert closure.note_numbers == [facts["note"]]
        assert closure.revision == facts["revision"]
        assert closure.closes is {"yes": True, "no": False}[facts["closes"]]
        assert closure.closed_by is not None
        assert closure.closed_by.value == facts["sender"]
        assert closure.closed_by.evidence.locator == "header:from"
        assert closure.closed_at is not None
        assert closure.closed_at.value == datetime.fromisoformat(facts["sent"])
        assert closure.source is ClosureSource.EMAIL
        assert closure.closer_role is not None
        assert closure.closer_role.value is Role.ENGINEER_OF_RECORD


def test_closing_reply_cites_its_own_new_text() -> None:
    path = DATA / "ALPHA/GEN-1/gen-1-comment-1-2.eml"
    data = path.read_bytes()
    (closure,) = _read(data, path.name).closures
    message = parse_mail(data, file_name=path.name)
    assert closure.statement is not None
    quote = closure.statement.evidence.quote
    assert closure.statement.evidence.locator == "body"
    assert quote.startswith("Confirming that review comment 1")
    start = message.body.text.index(quote)
    assert message.body.in_new_text(start, start + len(quote))
    assert closure.submittal_number == "26 32 13-001"
    assert closure.full_coverage is True


def test_a_request_to_close_is_not_a_closure() -> None:
    result = _read(email("Please confirm comment 1 can be closed." + SIGNED))
    assert result.closures == []
    assert result.issues == []


def test_quoted_closure_in_a_reply_does_not_count() -> None:
    body = (
        "Thanks, we will update the drawings.\n\n"
        "On Wed, 08 Jul 2026 at 16:45, Bram Zielinski <b@x.example> wrote:\n"
        "> Comment 1 is closed.\n"
    )
    assert _read(email(body)).closures == []


def _single(body: str, **kwargs: Any) -> NoteClosure:
    (closure,) = _read(email(body + SIGNED, **kwargs)).closures
    return closure


def test_several_notes_closed_in_one_sentence() -> None:
    closure = _single("Comments 1 and 2 on submittal 26 23 00-003 Rev B are now closed.")
    assert closure.note_numbers == ["1", "2"]
    assert closure.closes is True
    assert closure.full_coverage is True
    assert closure.revision == "B"


def test_a_limited_closure_does_not_cover_the_whole_note() -> None:
    closure = _single("Comment 2 is closed except for the nameplate wording.")
    assert closure.closes is True
    assert closure.full_coverage is False


@pytest.mark.parametrize(
    "sentence",
    [
        "Comment 1 will be closed once the revised sheet is received.",
        "Comment 1 is closed if the factory confirms the rating.",
        "Comment 1 should be closed.",
    ],
)
def test_a_conditional_or_future_closure_is_unclear(sentence: str) -> None:
    closure = _single(sentence)
    assert closure.closes is None
    assert closure.full_coverage is None


@pytest.mark.parametrize(
    "sentence",
    [
        "Comment 1 remains open.",
        "Comment 1 is not closed.",
        "The revised sheet does not address comment 1.",
        "We have reopened comment 1.",
    ],
)
def test_keep_open_wording(sentence: str) -> None:
    closure = _single(sentence)
    assert closure.closes is False


def test_mixed_stances_give_one_response_per_note_set() -> None:
    result = _read(email("Comment 1 is closed. Comment 2 remains open." + SIGNED))
    assert [(c.note_numbers, c.closes) for c in result.closures] == [(["1"], True), (["2"], False)]


def test_a_sentence_without_a_number_takes_the_subject_number() -> None:
    closure = _single("The revised sheet resolves it. It is closed.", subject="Re: comment 3")
    assert closure.note_numbers == ["3"]


def test_a_response_naming_no_note_is_reported() -> None:
    result = _read(email("The comment is closed." + SIGNED, subject="Re: drawings"))
    assert result.closures == []
    assert [(i.field, i.reason) for i in result.issues] == [
        ("note_closure.note_numbers", "missing")
    ]


def test_without_a_display_name_the_sign_off_names_the_closer() -> None:
    closure = _single("Comment 1 is closed.", sender="b.zielinski@aldermoor.example")
    assert closure.closed_by is not None
    assert closure.closed_by.value == "Bram Zielinski"
    assert closure.closed_by.evidence.locator == "body"
    assert closure.closer_role is not None
    assert closure.closer_role.value is Role.ENGINEER_OF_RECORD


def test_a_role_under_another_name_is_not_the_closers() -> None:
    body = "Comment 1 is closed.\n\nRegards,\nWren Yardley\nOwner's Representative\n"
    (closure,) = _read(email(body)).closures
    assert closure.closed_by is not None
    assert closure.closed_by.value == "Bram Zielinski"
    assert closure.closer_role is None


def test_a_send_time_without_a_zone_is_not_guessed() -> None:
    result = _read(email("Comment 1 is closed." + SIGNED, sent="Wed, 08 Jul 2026 16:45:00"))
    (closure,) = result.closures
    assert closure.closed_at is None
    assert ("note_closure.closed_at", "missing") in {(i.field, i.reason) for i in result.issues}


def test_note_number_lists_and_ranges() -> None:
    assert note_numbers("comments 1 to 3 and 5") == ["1", "2", "3", "5"]
    assert note_numbers("Item #4 and note no. 7") == ["4", "7"]
    assert note_numbers("review comments on 26 33 53-030") == []


def test_a_letter_closes_notes_with_its_printed_date_and_signature() -> None:
    data = text_pdf(
        [
            "Aldermoor Consulting Engineers",
            "Date: 12 August 2026",
            "Re: Submittal 26 13 00-207 Rev B",
            "Review comments 1 and 2 are closed.",
            "Regards,",
            "Ana Ruiz",
            "Engineer of Record",
        ]
    )
    result = _read(data, "letter.pdf", source=ClosureSource.RFI)
    assert result.issues == []
    (closure,) = result.closures
    assert closure.note_numbers == ["1", "2"]
    assert closure.closes is True
    assert closure.source is ClosureSource.RFI
    assert closure.submittal_number == "26 13 00-207"
    assert closure.revision == "B"
    assert closure.closure_date is not None
    assert closure.closure_date.value == date(2026, 8, 12)
    assert closure.closed_by is not None
    assert closure.closed_by.value == "Ana Ruiz"
    assert closure.closed_by.evidence.page == 1
    assert closure.closer_role is not None
    assert closure.closer_role.value is Role.ENGINEER_OF_RECORD
