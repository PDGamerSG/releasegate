"""Ordering revisions of one document without guessing.

A revision chain is ordered from three signals, in this order of authority:

1. **Explicit supersession.** A revision that says "supersedes Rev 2" sits after Rev 2.
2. **Revision labels.** ``0 < 1 < 2`` or ``A < B < C`` (``Z < AA``). Labels are compared
   only when every label in the chain has the same kind, because a mixed chain
   (``A, B, 0``) follows a convention the documents do not state.
3. **Dates.** Used to order revisions whose labels cannot be compared, and always used to
   check the order: a later revision dated before an earlier one makes the chain
   ambiguous, because one of the two signals is wrong and the code cannot tell which.

When the signals do not settle one order, :func:`order_revisions` reports why, and the
caller answers ``needs_human`` instead of picking one.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from itertools import pairwise

from releasegate_core.evidence import Evidence

_LABEL = re.compile(r"^(?:REV(?:ISION)?|R)?[\s.:#-]*0*(\d+|[A-Z]{1,2})$")


class OrderBasis(StrEnum):
    SINGLE = "single_revision"
    EXPLICIT_SUPERSESSION = "explicit_supersession"
    REVISION_LABELS = "revision_labels"
    DATES = "revision_dates"


@dataclass(frozen=True, slots=True)
class RevisionKey:
    """What ordering needs from one revision record."""

    index: int
    """Position of the record in the caller's list."""
    label: str
    """The revision as printed, for example ``Rev 03`` or ``B``."""
    evidence: Evidence
    revision_date: date | None = None
    supersedes: str | None = None
    """The revision this one names as superseded, as printed."""


@dataclass(frozen=True, slots=True)
class OrderProblem:
    code: str
    detail: str
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True, slots=True)
class RevisionOrder:
    """Indices oldest first, or the problems that prevent an order."""

    order: tuple[int, ...] = ()
    basis: OrderBasis | None = None
    problems: tuple[OrderProblem, ...] = field(default=())

    @property
    def settled(self) -> bool:
        return not self.problems and bool(self.order)


def normalize_label(label: str) -> str | None:
    """``Rev 03`` to ``3``, ``rev. b`` to ``B``; ``None`` when it is not a revision label."""
    match = _LABEL.match(" ".join(label.upper().split()))
    if match is None:
        return None
    value = match.group(1)
    return str(int(value)) if value.isdigit() else value


def same_revision(a: str, b: str) -> bool:
    """Whether two printed labels name the same revision (``Rev B`` and ``B``)."""
    left, right = normalize_label(a), normalize_label(b)
    if left is None or right is None:
        return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()
    return left == right


def _label_key(normal: str) -> tuple[int, int, str]:
    if normal.isdigit():
        return (0, int(normal), "")
    return (1, len(normal), normal)


def _explicit(keys: Sequence[RevisionKey], normal: dict[int, str]) -> list[int] | None:
    """The chain given by ``supersedes`` links, when they link every revision in one line."""
    by_label = {normal[k.index]: k.index for k in keys}
    successor: dict[int, int] = {}
    for key in keys:
        if key.supersedes is None:
            continue
        target = normalize_label(key.supersedes)
        if target is None or target not in by_label or by_label[target] == key.index:
            return None
        older = by_label[target]
        if older in successor:
            return None
        successor[older] = key.index
    if len(successor) != len(keys) - 1:
        return None
    heads = [k.index for k in keys if k.index not in successor.values()]
    if len(heads) != 1:
        return None
    chain = [heads[0]]
    while chain[-1] in successor:
        chain.append(successor[chain[-1]])
    return chain if len(chain) == len(keys) else None


def _date_conflicts(keys: dict[int, RevisionKey], order: Sequence[int]) -> list[OrderProblem]:
    problems: list[OrderProblem] = []
    dated = [(keys[i], keys[i].revision_date) for i in order]
    known = [(key, day) for key, day in dated if day is not None]
    for (earlier, earlier_day), (later, later_day) in pairwise(known):
        if later_day < earlier_day:
            problems.append(
                OrderProblem(
                    code="date_order_conflict",
                    detail=f"revision {later.label} is dated {later_day.isoformat()}, "
                    f"before revision {earlier.label} ({earlier_day.isoformat()})",
                    evidence=(earlier.evidence, later.evidence),
                )
            )
    return problems


def order_revisions(keys: Sequence[RevisionKey]) -> RevisionOrder:
    """Order the revisions of one document, oldest first, or explain why that is unsafe."""
    if not keys:
        return RevisionOrder()
    if len(keys) == 1:
        return RevisionOrder(order=(keys[0].index,), basis=OrderBasis.SINGLE)
    by_index = {k.index: k for k in keys}
    normal = {k.index: normalize_label(k.label) for k in keys}

    labels: dict[str, list[RevisionKey]] = {}
    for key in keys:
        labels.setdefault(normal[key.index] or key.label.strip().casefold(), []).append(key)
    repeated = [group for group in labels.values() if len(group) > 1]
    if repeated:
        return RevisionOrder(
            problems=tuple(
                OrderProblem(
                    code="duplicate_revision",
                    detail=f"{len(group)} different documents are revision {group[0].label}",
                    evidence=tuple(k.evidence for k in group),
                )
                for group in repeated
            )
        )

    readable = {i: n for i, n in normal.items() if n is not None}
    if len(readable) == len(keys):
        chain = _explicit(keys, readable)
        if chain is not None:
            return RevisionOrder(
                order=tuple(chain),
                basis=OrderBasis.EXPLICIT_SUPERSESSION,
                problems=tuple(_date_conflicts(by_index, chain)),
            )
        kinds = {readable[i].isdigit() for i in readable}
        if len(kinds) == 1:
            chain = sorted(readable, key=lambda i: _label_key(readable[i]))
            return RevisionOrder(
                order=tuple(chain),
                basis=OrderBasis.REVISION_LABELS,
                problems=tuple(_date_conflicts(by_index, chain)),
            )

    dates = [k.revision_date for k in keys]
    if all(d is not None for d in dates) and len(set(dates)) == len(dates):
        chain = sorted(by_index, key=lambda i: (by_index[i].revision_date, i))
        return RevisionOrder(order=tuple(chain), basis=OrderBasis.DATES)
    return RevisionOrder(
        problems=(
            OrderProblem(
                code="revision_order_unclear",
                detail="the revision labels cannot be compared ("
                + ", ".join(k.label for k in keys)
                + ") and the dates do not order every revision",
                evidence=tuple(k.evidence for k in keys),
            ),
        )
    )


__all__ = [
    "OrderBasis",
    "OrderProblem",
    "RevisionKey",
    "RevisionOrder",
    "normalize_label",
    "order_revisions",
    "same_revision",
]
