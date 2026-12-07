from __future__ import annotations

from email.message import EmailMessage
from email.policy import SMTP

from releasegate_docai.mail import MailMessage, build_threads, parse_eml

from .conftest import DATA


def _message(
    message_id: str,
    date: str | None,
    subject: str,
    *,
    in_reply_to: str | None = None,
    references: str | None = None,
) -> MailMessage:
    message = EmailMessage(policy=SMTP)
    message["Message-ID"] = f"<{message_id}>"
    if date is not None:
        message["Date"] = date
    message["From"] = "o.ugarte@varrowby.example"
    message["Subject"] = subject
    if in_reply_to is not None:
        message["In-Reply-To"] = f"<{in_reply_to}>"
    if references is not None:
        message["References"] = references
    message.set_content(f"Body of {message_id}.")
    return parse_eml(message.as_bytes(), doc_id=f"doc_{message_id.split('@')[0]}")


def _ids(messages: tuple[MailMessage, ...]) -> list[str | None]:
    return [m.message_id for m in messages]


def test_replies_follow_their_parents_whatever_the_input_order() -> None:
    a = _message("a@x", "Tue, 01 Dec 2026 09:00:00 +0000", "SWGR-B release")
    b = _message("b@x", "Tue, 01 Dec 2026 10:00:00 +0000", "Re: SWGR-B release", in_reply_to="a@x")
    c = _message(
        "c@x",
        "Tue, 01 Dec 2026 11:00:00 +0000",
        "Re: SWGR-B release",
        references="<a@x> <b@x>",
    )
    (thread,) = build_threads([c, a, b])
    assert _ids(thread.messages) == ["a@x", "b@x", "c@x"]
    assert thread.parents == {"doc_b": "doc_a", "doc_c": "doc_b"}
    assert thread.parent_of(c) == b
    assert thread.root == a
    assert thread.latest == c
    assert thread.issues == ()


def test_order_compares_sent_times_in_utc() -> None:
    a = _message("a@x", "Tue, 01 Dec 2026 09:00:00 +0000", "SWGR-B release")
    india = _message(
        "b@x", "Tue, 01 Dec 2026 10:20:00 +0530", "Re: SWGR-B release", references="<a@x>"
    )
    london = _message(
        "c@x", "Tue, 01 Dec 2026 05:00:00 +0000", "Re: SWGR-B release", references="<a@x>"
    )
    (thread,) = build_threads([a, london, india])
    # 10:20 +05:30 is 04:50 UTC, ten minutes before 05:00 UTC.
    assert _ids(thread.messages) == ["a@x", "b@x", "c@x"]
    assert {i.reason for i in thread.issues} == {"reply_before_parent"}


def test_unrelated_messages_with_the_same_subject_are_not_merged() -> None:
    a = _message("a@x", "Tue, 01 Dec 2026 09:00:00 +0000", "Weekly status")
    b = _message("b@x", "Tue, 08 Dec 2026 09:00:00 +0000", "Weekly status")
    assert len(build_threads([a, b])) == 2


def test_a_reply_without_links_joins_the_one_thread_with_its_subject() -> None:
    a = _message("a@x", "Tue, 01 Dec 2026 09:00:00 +0000", "SWGR-B release")
    b = _message("b@x", "Tue, 01 Dec 2026 10:00:00 +0000", "RE: [EXTERNAL] SWGR-B release")
    (thread,) = build_threads([b, a])
    assert _ids(thread.messages) == ["a@x", "b@x"]


def test_a_reply_matching_two_threads_by_subject_stays_alone() -> None:
    a = _message("a@x", "Tue, 01 Dec 2026 09:00:00 +0000", "Weekly status")
    b = _message("b@x", "Tue, 08 Dec 2026 09:00:00 +0000", "Weekly status")
    c = _message("c@x", "Tue, 08 Dec 2026 10:00:00 +0000", "Re: Weekly status")
    assert sorted(len(t.messages) for t in build_threads([a, b, c])) == [1, 1, 1]


def test_a_message_without_a_date_follows_its_parent_and_is_flagged() -> None:
    a = _message("a@x", "Tue, 01 Dec 2026 09:00:00 +0000", "SWGR-B release")
    b = _message("b@x", None, "Re: SWGR-B release", in_reply_to="a@x")
    c = _message("c@x", "Tue, 01 Dec 2026 11:00:00 +0000", "Re: SWGR-B release", in_reply_to="a@x")
    (thread,) = build_threads([b, c, a])
    assert _ids(thread.messages) == ["a@x", "c@x", "b@x"]
    assert [(i.doc_id, i.reason) for i in thread.issues] == [("doc_b", "no_date")]


def test_threads_are_ordered_by_their_first_message() -> None:
    late = _message("a@x", "Tue, 08 Dec 2026 09:00:00 +0000", "Second topic")
    early = _message("b@x", "Tue, 01 Dec 2026 09:00:00 +0000", "First topic")
    assert [t.root.message_id for t in build_threads([late, early])] == ["b@x", "a@x"]


def test_cyclic_reply_headers_keep_messages_readable() -> None:
    a = _message("a@x", "Tue, 01 Dec 2026 09:00:00 +0000", "Re: Update", in_reply_to="b@x")
    b = _message("b@x", "Tue, 01 Dec 2026 10:00:00 +0000", "Re: Update", in_reply_to="a@x")
    (thread,) = build_threads([b, a])
    assert _ids(thread.messages) == ["a@x", "b@x"]
    assert {issue.reason for issue in thread.issues} == {"reply_cycle"}


def test_synthetic_comment_threads_are_rebuilt_in_order() -> None:
    paths = sorted(DATA.glob("*/*/*-comment-*.eml"), reverse=True)
    messages = [parse_eml(p.read_bytes(), file_name=p.name) for p in paths]
    threads = build_threads(messages)
    replies = [t for t in threads if len(t.messages) > 1]
    assert replies, "the synthetic set has comment threads"
    for thread in threads:
        assert thread.issues == ()
        names = [m.file_name or "" for m in thread.messages]
        assert names == sorted(names)
        for message in thread.messages[1:]:
            parent = thread.parent_of(message)
            assert parent is not None
            assert parent.sent is not None
            assert message.sent is not None
            assert parent.sent <= message.sent
