"""Thread reconstruction: which messages answer which, and in what order they were sent.

Messages are joined by ``In-Reply-To`` and ``References`` first. A message that names no
known parent joins a thread by subject only when its subject says it is a reply or a
forward (``Re:``, ``FW:``), and only when exactly one thread has that subject; two
unrelated messages that happen to share a subject are never merged.

Inside a thread a reply always comes after the message it answers. Otherwise messages run
in the order they were sent, compared in UTC, so ``10:20 +05:30`` comes before
``09:00 +00:00`` on the same day. A message with no readable date is placed after its
parent, or last, and an issue says its position is not certain. A reply dated before its
parent is reported too: the clock of one of the senders was wrong, or the link is.
"""

from __future__ import annotations

import heapq
from collections.abc import Sequence
from dataclasses import dataclass, field

from releasegate_core.records import ExtractionIssue
from releasegate_docai.mail.headers import has_reply_prefix, thread_subject
from releasegate_docai.mail.models import MailMessage


@dataclass(frozen=True, slots=True)
class Thread:
    """Messages of one conversation, oldest first."""

    messages: tuple[MailMessage, ...]
    parents: dict[str, str] = field(default_factory=dict[str, str])
    """``doc_id`` of each message to the ``doc_id`` of the message it answers."""
    issues: tuple[ExtractionIssue, ...] = ()

    @property
    def subject(self) -> str:
        return thread_subject(self.messages[0].subject)

    @property
    def root(self) -> MailMessage:
        return self.messages[0]

    @property
    def latest(self) -> MailMessage:
        return self.messages[-1]

    def parent_of(self, message: MailMessage) -> MailMessage | None:
        parent = self.parents.get(message.doc_id)
        return next((m for m in self.messages if m.doc_id == parent), None)


class _Groups:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))

    def find(self, item: int) -> int:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def join(self, a: int, b: int) -> None:
        self.parent[self.find(a)] = self.find(b)


def _reply_parent(message: MailMessage, by_id: dict[str, int]) -> int | None:
    """The known message this one answers: ``In-Reply-To``, else the newest reference."""
    candidates = [message.in_reply_to, *reversed(message.references)]
    for message_id in candidates:
        if message_id is not None and message_id in by_id and message_id != message.message_id:
            return by_id[message_id]
    return None


def _order(
    members: list[int], messages: Sequence[MailMessage], parent: dict[int, int]
) -> tuple[list[int], list[int]]:
    """Replies after their parents; otherwise by sent time, then input order."""
    children: dict[int, list[int]] = {m: [] for m in members}
    waiting = dict.fromkeys(members, 0)
    for child, par in parent.items():
        if child in waiting and par in children:
            children[par].append(child)
            waiting[child] += 1

    def key(index: int) -> tuple[int, float, int]:
        sent = messages[index].sent
        return (1, 0.0, index) if sent is None else (0, sent.timestamp(), index)

    ready = [(key(m), m) for m in members if waiting[m] == 0]
    heapq.heapify(ready)
    order: list[int] = []
    while ready:
        _, current = heapq.heappop(ready)
        order.append(current)
        for child in children[current]:
            waiting[child] -= 1
            if waiting[child] == 0:
                heapq.heappush(ready, (key(child), child))
    stuck = sorted((m for m in members if waiting[m]), key=key)
    return order + stuck, stuck


def build_threads(messages: Sequence[MailMessage]) -> list[Thread]:
    """Group messages into threads, each oldest first; threads ordered by first message."""
    by_id: dict[str, int] = {}
    for index, message in enumerate(messages):
        if message.message_id is not None:
            by_id.setdefault(message.message_id, index)
    groups = _Groups(len(messages))
    parent: dict[int, int] = {}
    for index, message in enumerate(messages):
        found = _reply_parent(message, by_id)
        if found is not None:
            parent[index] = found
            groups.join(index, found)

    linked = {groups.find(i) for i in parent} | {groups.find(p) for p in parent.values()}
    for index, message in enumerate(messages):
        if index in parent or not has_reply_prefix(message.subject):
            continue
        subject = thread_subject(message.subject)
        roots = {
            groups.find(other)
            for other, candidate in enumerate(messages)
            if other != index
            and thread_subject(candidate.subject) == subject
            and groups.find(other) != groups.find(index)
            and (groups.find(other) in linked or not has_reply_prefix(candidate.subject))
        }
        if len(roots) == 1:
            groups.join(index, roots.pop())

    members: dict[int, list[int]] = {}
    for index in range(len(messages)):
        members.setdefault(groups.find(index), []).append(index)

    threads: list[Thread] = []
    for indices in members.values():
        order, stuck = _order(indices, messages, parent)
        uncertain = set(stuck)
        issues: list[ExtractionIssue] = []
        for index in order:
            message = messages[index]
            if index in uncertain:
                issues.append(
                    ExtractionIssue(
                        doc_id=message.doc_id,
                        field="thread_order",
                        reason="reply_cycle",
                        detail="a reply cycle prevents ordering this message by its parent",
                    )
                )
            if message.sent is None:
                issues.append(
                    ExtractionIssue(
                        doc_id=message.doc_id,
                        field="thread_order",
                        reason="no_date",
                        detail="placed after the message it answers, or last; "
                        "its position is not certain",
                    )
                )
            above = parent.get(index)
            if above is None or index in uncertain:
                continue
            sent, parent_sent = message.sent, messages[above].sent
            if sent is not None and parent_sent is not None and sent < parent_sent:
                issues.append(
                    ExtractionIssue(
                        doc_id=message.doc_id,
                        field="thread_order",
                        reason="reply_before_parent",
                        detail=f"dated {sent.isoformat()}, before the message it answers "
                        f"({parent_sent.isoformat()})",
                    )
                )
        threads.append(
            Thread(
                messages=tuple(messages[i] for i in order),
                parents={
                    messages[i].doc_id: messages[parent[i]].doc_id
                    for i in order
                    if i in parent and i not in uncertain
                },
                issues=tuple(issues),
            )
        )
    threads.sort(key=_first_key)
    return threads


def _first_key(thread: Thread) -> tuple[int, float]:
    sent = thread.root.sent
    return (1, 0.0) if sent is None else (0, sent.timestamp())


__all__ = ["Thread", "build_threads"]
