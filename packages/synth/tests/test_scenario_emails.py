from __future__ import annotations

import email
from datetime import date
from email import policy
from typing import Any, cast

import pytest

from releasegate_core.enums import Role
from releasegate_synth.documents.emails import build_thread, render_thread
from releasegate_synth.documents.office import at
from releasegate_synth.documents.scenario_emails import (
    EARLY_RELEASE,
    NOTE_CLOSED,
    NOTE_NOT_CLOSED,
    OWNER_APPROVAL,
    RETURNED_ON,
    EarlyReleaseEmail,
    NoteClosureEmail,
    OwnerApprovalEmail,
    ReturnedOnEmail,
)
from releasegate_synth.registry import World

SENT = at(2026, 9, 3, 10, 30, "Asia/Kolkata")


def _body(raw: bytes) -> str:
    message = email.message_from_bytes(raw, policy=policy.default)
    part = message.get_body(preferencelist=("plain",))
    assert part is not None
    return " ".join(str(cast(Any, part).get_content()).split())


def _people(world: World) -> dict[str, Any]:
    project = world.project("ALPHA")
    return {
        "eor": world.people_at(project.engineer_id, Role.ENGINEER_OF_RECORD)[0],
        "rep": world.people_at(project.owner_id, Role.OWNER_REPRESENTATIVE)[0],
        "pe": world.people_at(project.contractor_id, Role.PROJECT_ENGINEER)[0],
        "buyer": world.people_at(project.contractor_id, Role.BUYER)[0],
    }


def test_every_scenario_type_has_three_distinct_wordings() -> None:
    for templates in (NOTE_CLOSED, NOTE_NOT_CLOSED, EARLY_RELEASE, RETURNED_ON, OWNER_APPROVAL):
        assert len(set(templates)) >= 3


@pytest.mark.parametrize("variant", [0, 1, 2])
@pytest.mark.parametrize("closes", [True, False])
def test_note_emails(world: World, variant: int, closes: bool) -> None:
    people = _people(world)
    scenario = NoteClosureEmail(
        sender=people["eor"],
        to=(people["pe"],),
        sent=SENT,
        variant=variant,
        note=3,
        submittal="26 23 00-003",
        revision="B",
        sheet="E-102 Rev C",
        closes=closes,
    )
    raw = render_thread(build_thread(f"note-{variant}", "SWGR-A comment 3", [scenario.message()]))
    body = _body(raw[0])
    assert "3" in body
    assert "26 23 00-003" in body
    assert people["eor"].name in body
    words = ("closed", "resolved")
    if closes:
        assert any(w in body for w in words)
    else:
        assert "closed yet" in body or "remains open" in body or "No decision" in body


@pytest.mark.parametrize("variant", [0, 1, 2])
def test_early_release_emails_state_scope_and_window(world: World, variant: int) -> None:
    people = _people(world)
    scenario = EarlyReleaseEmail(
        sender=people["rep"],
        to=(people["pe"],),
        cc=(people["buyer"],),
        sent=SENT,
        variant=variant,
        tag="SWGR-A",
        scope="sections 1-2",
        start=date(2026, 9, 3),
        end=date(2026, 10, 2),
    )
    body = _body(
        render_thread(build_thread(f"er-{variant}", "SWGR-A release", [scenario.message()]))[0]
    )
    assert "sections 1-2" in body
    assert "SWGR-A" in body
    expected = [
        ("September 3, 2026", "October 2, 2026"),
        ("2026-09-03", "2026-10-02"),
        ("3 Sep 2026", "2 Oct 2026"),
    ][variant]
    for day in expected:
        assert day in body


@pytest.mark.parametrize("variant", [0, 1, 2])
def test_returned_on_emails_state_a_date(world: World, variant: int) -> None:
    people = _people(world)
    scenario = ReturnedOnEmail(
        sender=people["eor"],
        to=(people["pe"],),
        sent=SENT,
        variant=variant,
        submittal="26 23 00-003",
        revision="B",
        returned=date(2026, 8, 19),
        disposition="Make corrections noted",
    )
    body = _body(render_thread(build_thread(f"ret-{variant}", "Returned", [scenario.message()]))[0])
    assert ["August 19, 2026", "2026-08-19", "19 Aug 2026"][variant] in body
    assert "Make corrections noted" in body


def test_a_closure_can_be_a_reply_in_a_thread(world: World) -> None:
    people = _people(world)
    question = NoteClosureEmail(
        sender=people["eor"],
        to=(people["pe"],),
        sent=SENT,
        note=3,
        submittal="26 23 00-003",
        revision="B",
        sheet="E-102 Rev C",
        closes=False,
    ).message()
    closure = NoteClosureEmail(
        sender=people["eor"],
        to=(people["pe"],),
        sent=at(2026, 9, 10, 9, 0, "Asia/Kolkata"),
        variant=1,
        note=3,
        submittal="26 23 00-003",
        revision="B",
        sheet="E-102 Rev C",
    ).message()
    raws = render_thread(build_thread("note3", "Comment 3", [question, closure]))
    reply = _body(raws[1])
    assert reply.index("can be considered resolved") < reply.index("> We are still reviewing")


@pytest.mark.parametrize("variant", [0, 1, 2])
def test_owner_approval_emails_name_the_revision(world: World, variant: int) -> None:
    people = _people(world)
    scenario = OwnerApprovalEmail(
        sender=people["rep"],
        to=(people["pe"],),
        sent=SENT,
        variant=variant,
        tag="SWGR-G1",
        submittal="26 23 00-010",
        revision="A",
    )
    body = _body(render_thread(build_thread(f"ok-{variant}", "Approval", [scenario.message()]))[0])
    assert "26 23 00-010" in body
    assert "Rev A" in body or "revision A" in body
    assert "Owner" in body
    assert people["rep"].name in body
