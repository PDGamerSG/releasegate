from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from releasegate_docai.mail.headers import (
    has_reply_prefix,
    read_addresses,
    read_date,
    read_header_fields,
    read_message_ids,
    thread_subject,
    unfold,
)

IST = timezone(timedelta(hours=5, minutes=30))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mon, 24 Aug 2026 09:10:00 +0530", datetime(2026, 8, 24, 9, 10, tzinfo=IST)),
        ("Tue, 01 Dec 2026 14:10:00 -0700", datetime(2026, 12, 1, 21, 10, tzinfo=UTC)),
        ("1 Dec 2026 14:10 GMT", datetime(2026, 12, 1, 14, 10, tzinfo=UTC)),
        ("Tue, 01 Dec 2026 09:10:00 EST", datetime(2026, 12, 1, 14, 10, tzinfo=UTC)),
        ("2026-12-01T14:10:00+05:30", datetime(2026, 12, 1, 14, 10, tzinfo=IST)),
    ],
)
def test_dates_keep_their_offset(text: str, expected: datetime) -> None:
    reading = read_date(text)
    assert reading.reason is None
    assert reading.value == expected


def test_the_written_offset_is_kept_not_converted() -> None:
    reading = read_date("Mon, 24 Aug 2026 09:10:00 +0530")
    assert reading.value is not None
    assert reading.value.utcoffset() == timedelta(hours=5, minutes=30)
    assert reading.value.hour == 9


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (None, "missing"),
        ("   ", "missing"),
        ("Tue, 01 Dec 2026 14:10:00 -0000", "no_timezone"),
        ("Tue, 01 Dec 2026 14:10:00", "no_timezone"),
        ("Tue, 01 Dec 2026 14:10:00 IST", "no_timezone"),
        ("2026-12-01T14:10:00", "no_timezone"),
        ("next Tuesday", "unreadable"),
    ],
)
def test_dates_without_a_zone_are_never_guessed(text: str | None, reason: str) -> None:
    reading = read_date(text)
    assert reading.value is None
    assert reading.reason == reason


def test_a_folded_header_is_read_on_one_line() -> None:
    assert unfold("\r\n <a@b.example>") == "<a@b.example>"
    assert unfold("Re: SWBD-1 comment 1,\r\n main breaker trip") == (
        "Re: SWBD-1 comment 1, main breaker trip"
    )


def test_addresses_decode_names_and_skip_malformed_entries() -> None:
    found = read_addresses(
        "=?utf-8?q?Bram_Zieli=C5=84ski?= <b.z@aldermoor.example>, not-an-address, "
        "o.ugarte@varrowby.example"
    )
    assert [(a.name, a.address) for a in found] == [
        ("Bram Zieliński", "b.z@aldermoor.example"),
        (None, "o.ugarte@varrowby.example"),
    ]
    assert read_addresses(None) == []


def test_message_ids_drop_brackets_comments_and_repeats() -> None:
    text = "<a@x.example> (Nikhil's message of Thu)\r\n <b@x.example> <a@x.example>"
    assert read_message_ids(text) == ["a@x.example", "b@x.example"]
    assert read_message_ids("bare@x.example") == ["bare@x.example"]
    assert read_message_ids("not an id") == []


@pytest.mark.parametrize(
    ("subject", "replied", "core"),
    [
        ("SWGR-B release", False, "swgr-b release"),
        ("Re: SWGR-B release", True, "swgr-b release"),
        ("RE: Fwd: [EXTERNAL] SWGR-B  release", True, "swgr-b release"),
        ("AW: SWGR-B release", True, "swgr-b release"),
        ("RE[2]: SWGR-B release", True, "swgr-b release"),
        ("[EXTERNAL] SWGR-B release", False, "swgr-b release"),
        ("Regarding SWGR-B release", False, "regarding swgr-b release"),
        (None, False, ""),
    ],
)
def test_subjects_lose_reply_prefixes_and_tags(
    subject: str | None, replied: bool, core: str
) -> None:
    assert has_reply_prefix(subject) is replied
    assert thread_subject(subject) == core


def test_missing_fields_become_issues_not_guesses() -> None:
    fields = read_header_fields({"subject": "SWGR-B release"}, "doc_1")
    assert fields.sent is None
    assert fields.sender is None
    assert fields.message_id is None
    assert {(i.field, i.reason) for i in fields.issues} == {
        ("date", "missing"),
        ("message_id", "missing"),
        ("from", "missing"),
    }
