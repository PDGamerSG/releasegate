"""Email threads: replies that quote earlier messages and carry attachments.

Approvals, note closures and early releases often live in email, buried in a thread.
A thread here is a list of messages in time order. Each reply gets ``Re:`` in its subject,
``In-Reply-To`` and ``References`` headers, and the previous message quoted below it, the
way mail clients do. The newest message's own words are what matter; quoted text is
history, and extraction must not mistake it for a new statement.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_synth.documents.office import Attachment, EmailSpec, render_eml
from releasegate_synth.registry import SyntheticPerson


class ThreadMessage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sender: SyntheticPerson
    to: Annotated[tuple[SyntheticPerson, ...], Field(min_length=1)]
    cc: tuple[SyntheticPerson, ...] = ()
    sent: AwareDatetime
    body: Annotated[str, Field(min_length=1)]
    attachments: tuple[Attachment, ...] = ()
    quote_previous: bool = True
    """Quote the previous message below this one, as most mail clients do."""


class ThreadError(ValueError):
    pass


def _quote_header(spec: EmailSpec) -> str:
    when = f"{spec.sent:%a, %d %b %Y at %H:%M}"
    return f"On {when}, {spec.sender.name} <{spec.sender.email}> wrote:"


def _quoted(body: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in body.rstrip().splitlines())


def reply_subject(subject: str) -> str:
    return subject if subject.lower().startswith("re:") else f"Re: {subject}"


def build_thread(
    thread_id: str, subject: str, messages: Sequence[ThreadMessage]
) -> list[EmailSpec]:
    """Turn messages in time order into linked email specs."""
    if not messages:
        raise ThreadError("a thread needs at least one message")
    for earlier, later in itertools.pairwise(messages):
        if later.sent < earlier.sent:
            raise ThreadError("thread messages must be in time order")
    specs: list[EmailSpec] = []
    for index, message in enumerate(messages):
        body = message.body.rstrip()
        previous = specs[-1] if specs else None
        if previous is not None and message.quote_previous:
            body = f"{body}\n\n{_quote_header(previous)}\n{_quoted(previous.body)}"
        specs.append(
            EmailSpec(
                message_id=f"{thread_id}-{index + 1}",
                sent=message.sent,
                sender=message.sender,
                to=message.to,
                cc=message.cc,
                subject=subject if previous is None else reply_subject(subject),
                body=body,
                in_reply_to=previous.full_message_id if previous else None,
                references=tuple(s.full_message_id for s in specs),
                attachments=message.attachments,
            )
        )
    return specs


def render_thread(specs: Sequence[EmailSpec]) -> list[bytes]:
    return [render_eml(spec) for spec in specs]
