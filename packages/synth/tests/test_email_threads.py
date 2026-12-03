from __future__ import annotations

import email
from email import policy
from email.message import EmailMessage
from typing import Any, cast

import pytest

from releasegate_core.enums import Role
from releasegate_synth.documents.emails import (
    ThreadError,
    ThreadMessage,
    build_thread,
    render_thread,
)
from releasegate_synth.documents.office import Attachment, at
from releasegate_synth.registry import World


def _parse(raw: bytes) -> EmailMessage:
    return email.message_from_bytes(raw, policy=policy.default)


def _body(message: EmailMessage) -> str:
    part = message.get_body(preferencelist=("plain",))
    assert part is not None
    return str(cast(Any, part).get_content())


def _thread(world: World) -> list[ThreadMessage]:
    project = world.project("ALPHA")
    gc = project.contractor_id
    eng = project.engineer_id
    buyer = world.people_at(gc, Role.BUYER)[0]
    pe = world.people_at(gc, Role.PROJECT_ENGINEER)[0]
    eor = world.people_at(eng, Role.ENGINEER_OF_RECORD)[0]
    return [
        ThreadMessage(
            sender=pe,
            to=(eor,),
            cc=(buyer,),
            sent=at(2026, 9, 1, 9, 15, "Asia/Kolkata"),
            body="Please see revised sheet E-102 Rev C addressing comment 3.",
            attachments=(Attachment(filename="E-102_RevC.pdf", content=b"%PDF-1.4 sample"),),
        ),
        ThreadMessage(
            sender=eor,
            to=(pe,),
            cc=(buyer,),
            sent=at(2026, 9, 2, 11, 5, "Asia/Kolkata"),
            body="Thanks. Comment 3 is closed per the revised sheet.",
        ),
        ThreadMessage(
            sender=pe,
            to=(eor,),
            sent=at(2026, 9, 2, 12, 0, "Asia/Kolkata"),
            body="Noted, thank you.",
        ),
    ]


def test_thread_headers_link_replies(world: World) -> None:
    specs = build_thread("alpha-swgr-note3", "SWGR-A comment 3", _thread(world))
    messages = [_parse(raw) for raw in render_thread(specs)]
    assert [m["Subject"] for m in messages] == [
        "SWGR-A comment 3",
        "Re: SWGR-A comment 3",
        "Re: SWGR-A comment 3",
    ]
    ids = [m["Message-ID"] for m in messages]
    assert messages[0]["In-Reply-To"] is None
    assert messages[1]["In-Reply-To"] == ids[0]
    assert messages[2]["In-Reply-To"] == ids[1]
    assert str(messages[2]["References"]).split() == ids[:2]
    assert all(m["X-Synthetic-Data"] == "true" for m in messages)


def test_replies_quote_the_previous_message(world: World) -> None:
    messages = [_parse(raw) for raw in render_thread(build_thread("t", "S", _thread(world)))]
    reply = _body(messages[1])
    assert reply.startswith("Thanks. Comment 3 is closed per the revised sheet.")
    assert "> Please see revised sheet E-102 Rev C addressing comment 3." in reply
    assert "wrote:" in reply
    last = _body(messages[2])
    assert "> Thanks. Comment 3 is closed" in last
    assert ">> Please see revised sheet" in last.replace("> > ", ">> ")


def test_attachments_survive_the_round_trip(world: World) -> None:
    first = _parse(render_thread(build_thread("t", "S", _thread(world)))[0])
    attachments = list(first.iter_attachments())
    assert [a.get_filename() for a in attachments] == ["E-102_RevC.pdf"]
    assert cast(Any, attachments[0]).get_content() == b"%PDF-1.4 sample"


def test_threads_are_deterministic(world: World) -> None:
    assert render_thread(build_thread("t", "S", _thread(world))) == render_thread(
        build_thread("t", "S", _thread(world))
    )


def test_messages_must_be_in_time_order(world: World) -> None:
    messages = _thread(world)
    with pytest.raises(ThreadError, match="time order"):
        build_thread("t", "S", [messages[1], messages[0]])


def test_reply_without_quote(world: World) -> None:
    messages = _thread(world)
    unquoted = [messages[0], messages[1].model_copy(update={"quote_previous": False})]
    reply = _parse(render_thread(build_thread("t", "S", unquoted))[1])
    assert "wrote:" not in _body(reply)
