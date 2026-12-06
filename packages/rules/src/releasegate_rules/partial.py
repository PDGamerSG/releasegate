"""What a valid partial release covers (SPEC §4.10, §6).

An early or partial release lets the supplier manufacture a stated scope before the
submittal review is complete: that is its whole purpose. So when R9 passes through
``R9.partial_release``, the failures that only say the review is not complete pass
*within the released scope*:

- ``R2.superseded_without_review``: a newer revision is waiting for review.
- ``R3.revise_and_resubmit`` and ``R3.for_record_only``: the reviewed revision does not
  yet permit fabrication.
- ``R4.note_open``: an open release-blocking note, in two cases only. When the note
  names the sections it concerns, none of them may be released. When it names no
  section, it must belong to a revision that came back revise and resubmit (or for
  record only), so it is one of the reasons for the resubmission the release lets the
  supplier work ahead of, and it must share no word with the released scope ("bypass
  cabinet" against "battery cabinets" is not covered). A note on an approved revision
  that names no section is never covered.

Nothing else is covered. A rejected submittal, a configuration mismatch (R5), an
unauthorized signer (R6), a later addendum (R7), a commercial prerequisite (R8) or
missing evidence (R10) still blocks or holds the package, and an unresolved result is
never covered. A covered result keeps its own evidence, adds the authorization's, and
records the code it replaced, so the proof trace shows both. The decision built from the
covered trace is ``ready_partial`` at best, never ``ready``.
"""

from __future__ import annotations

import re
from typing import Final

from releasegate_core.enums import EvidenceKind, RuleId, RuleStatus
from releasegate_rules.result import RuleResult
from releasegate_rules.trace import ProofTrace, TraceEntry

PARTIAL_RELEASE: Final = "R9.partial_release"
COVERED_CODE: Final = "covered_by_partial_release"

COVERED_FAILURES: Final = frozenset(
    {"R2.superseded_without_review", "R3.revise_and_resubmit", "R3.for_record_only"}
)
NOTE_OPEN: Final = "R4.note_open"
RESUBMIT: Final = frozenset({"R3.revise_and_resubmit", "R3.for_record_only"})
"""R3 failures that mean the review asked for a new revision."""

_SCOPE_FILLER: Final = frozenset(
    {"section", "sections", "and", "or", "the", "of", "only", "for", "all", "to", "a", "an"}
)

_SECTION_REF = re.compile(
    r"\bsections?\s+(?:nos?\.?\s*)?(?P<first>\d{1,3})"
    r"(?:\s*(?P<joint>-|\u2013|to|through|and|,)\s*(?P<second>\d{1,3}))?",
    re.IGNORECASE,
)


def note_sections(result: RuleResult) -> set[int]:
    """The section numbers the note's own text names (``Revise sections 3 to 5``)."""
    found: set[int] = set()
    for evidence in result.evidence:
        if evidence.kind is not EvidenceKind.DOCUMENT:
            continue
        for match in _SECTION_REF.finditer(evidence.quote):
            first = int(match["first"])
            second = int(match["second"]) if match["second"] else first
            if match["joint"] in {"-", "\u2013", "to", "through"} and second >= first:
                found.update(range(first, second + 1))
            else:
                found.update({first, second})
    return found


_GENERIC_PARTS: Final = frozenset(
    {
        "cabinet",
        "assembly",
        "unit",
        "module",
        "panel",
        "enclosure",
        "equipment",
        "compartment",
        "cubicle",
        "rack",
        "lineup",
        "frame",
    }
)
"""Words that name a kind of part, not a part: ``bypass cabinet`` and ``battery cabinet``
are different parts that share only ``cabinet``."""

_NOT_QUALIFIERS: Final = frozenset(
    {
        "a",
        "an",
        "the",
        "each",
        "every",
        "all",
        "any",
        "this",
        "that",
        "these",
        "those",
        "its",
        "their",
        "our",
        "your",
        "per",
        "of",
        "in",
        "on",
        "for",
        "to",
        "with",
        "at",
        "by",
        "from",
        "and",
        "or",
        "new",
        "existing",
        "other",
        "same",
        "one",
        "two",
        "both",
        "is",
        "are",
        "provide",
        "add",
        "replace",
        "remove",
        "revise",
        "relocate",
        "check",
        "confirm",
        "show",
        "verify",
        "modify",
        "move",
        "resize",
        "update",
        "correct",
        "fix",
        "rework",
    }
)
"""Words before a part word that do not say which part it is."""


def _word_list(text: str) -> list[str]:
    """Lower-case words in order, a plural ``s`` dropped, so ``cabinets`` meets ``cabinet``."""
    found = [w.lower() for w in re.findall(r"[A-Za-z]{3,}", text)]
    return [w[:-1] if w.endswith("s") and len(w) > 3 else w for w in found]


def _words(text: str) -> set[str]:
    return set(_word_list(text))


def _touches(note: RuleResult, scope: str) -> bool:
    """Whether the note's own text may concern the released scope.

    A shared word counts, except a generic part word (``cabinet``) that the note qualifies
    every time with a word of its own (``bypass cabinet``): that names another part. A
    generic word the note leaves bare (``the cabinet``) could be the released one, so it
    counts.
    """
    filler = {w.rstrip("s") for w in _SCOPE_FILLER} | _SCOPE_FILLER
    wanted = _words(scope) - filler
    for evidence in note.evidence:
        if evidence.kind is not EvidenceKind.DOCUMENT:
            continue
        said = [w.lower() for w in re.findall(r"[A-Za-z0-9]+", evidence.quote)]
        said = [w[:-1] if w.endswith("s") and len(w) > 3 else w for w in said]
        for i, word in enumerate(said):
            if word not in wanted:
                continue
            if word not in _GENERIC_PARTS:
                return True
            before = said[i - 1] if i > 0 else None
            if before is None or before in filler or before in wanted:
                return True
            if before in _NOT_QUALIFIERS or before.isdigit():
                return True
    return False


def _review_key(result: RuleResult) -> tuple[str, str]:
    return (
        " ".join(result.inputs.get("submittal_number", "").split()),
        result.inputs.get("reviewed_revision", "").strip(),
    )


def _resubmitted(trace: ProofTrace) -> set[tuple[str, str]]:
    """The reviewed revisions R3 found returned for a new revision."""
    return {
        _review_key(r)
        for r in trace.entry(RuleId.R3).results
        if r.status is RuleStatus.FAIL and r.code in RESUBMIT
    }


def _released(release: RuleResult) -> set[int]:
    text = release.inputs.get("sections", "")
    return {int(part) for part in text.split(",") if part.strip().isdigit()}


def _cover(
    result: RuleResult,
    release: RuleResult,
    released: set[int],
    resubmitted: set[tuple[str, str]],
) -> RuleResult:
    if result.status is not RuleStatus.FAIL:
        return result
    scope = release.inputs.get("scope", "").strip() or "the released scope"
    if result.code in COVERED_FAILURES:
        detail = (
            f"Passes for {scope} only, through the written early release (R9). "
            f"Outside that scope: {result.detail}"
        )
    elif result.code == NOTE_OPEN:
        concerned = note_sections(result)
        if concerned:
            if not released or concerned & released:
                return result
            detail = (
                f"The open note concerns sections {_listed(concerned)}, outside the released "
                f"sections {_listed(released)}: {result.detail}"
            )
        else:
            key = _review_key(result)
            if not key[1] or key not in resubmitted or _touches(result, scope):
                return result
            detail = (
                f"Passes for {scope} only, through the written early release (R9): the open "
                f"note belongs to revision {key[1]}, which was returned for resubmission, and "
                f"names nothing in the released scope. {result.detail}"
            )
    else:
        return result
    return RuleResult.passed(
        result.rule,
        code=f"{result.rule.value}.{COVERED_CODE}",
        detail=detail,
        evidence=(result.evidence[0], *result.evidence[1:], *release.evidence[:1]),
        subject=result.subject,
        inputs={**result.inputs, "covered_code": result.code, "released_scope": scope},
    )


def _listed(numbers: set[int]) -> str:
    return ", ".join(str(n) for n in sorted(numbers))


def apply_partial_release(trace: ProofTrace) -> ProofTrace:
    """The trace with the failures a valid partial release covers passed within its scope.

    Unchanged unless R9 passes with exactly one ``R9.partial_release`` result.
    """
    r9 = trace.entry(RuleId.R9)
    releases = [r for r in r9.results if r.code == PARTIAL_RELEASE]
    if r9.status is not RuleStatus.PASS or len(releases) != 1:
        return trace
    release = releases[0]
    released = _released(release)
    resubmitted = _resubmitted(trace)
    entries: list[TraceEntry] = []
    for entry in trace.entries:
        if entry.rule in (RuleId.R2, RuleId.R3, RuleId.R4):
            results = tuple(_cover(r, release, released, resubmitted) for r in entry.results)
            entry = TraceEntry(rule=entry.rule, title=entry.title, results=results)
        entries.append(entry)
    return ProofTrace(entries=tuple(entries))


__all__ = [
    "COVERED_CODE",
    "COVERED_FAILURES",
    "NOTE_OPEN",
    "RESUBMIT",
    "apply_partial_release",
    "note_sections",
]
