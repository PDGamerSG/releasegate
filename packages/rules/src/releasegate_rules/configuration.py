"""``match_configuration`` (SPEC §5, tool 3): does the approved submittal show what the PO buys?

**What is compared.** Every attribute in the package type's catalog is read on two sides:
the *controlling* PO revision (the latest executed one, from tool 2) and the *reviewed*
submittal revision (the latest one a stamp names). Each side is read by
:func:`~releasegate_rules.values.read_value`, so units and notations are normalized
before any comparison. The catalog's mode decides what agrees: ``exact``, ``at_least``
and ``at_most`` (the submittal's rating against the PO's), ``set_equal`` and
``tolerance``.

**Statuses.** Each attribute is a ``match`` or a ``mismatch``; ``missing`` when one side
does not state it; ``unreadable`` when the text cannot be read as its kind or states two
values; ``review`` when free text still differs after normalizing; or ``not_stated``
when neither side states it. Only release-critical attributes, as the catalog and the
project policy define them, decide the outcome; the rest are reported. Missing,
unreadable and review are never treated as a match: they make the outcome
``unresolved``, which the readiness rules turn into ``needs_human``. An attribute
neither document states sets no requirement, but the outcome is never ``match`` unless
at least one release-critical attribute was stated on both sides and compared.

**Changes after approval.** The approval date is the earliest date on the stamps naming
the reviewed revision. The PO revision in effect then is the latest one dated on or
before it. Each attribute that differs between that revision and the controlling one is
a change made after approval (adversarial cases 1 and 2). A release-critical change
fails unless the approved submittal already shows the new value; a non-critical change
is only noted.

**PO revisions are read as restatements.** Each revision is taken to state the whole
order. An attribute stated in an earlier revision but not in the controlling one is
``missing``, never carried forward silently; the finding names the earlier value so a
person can confirm whether a change-only revision left it unchanged.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_core.catalog import (
    AttributeCatalog,
    AttributeSpec,
    ComparisonMode,
    ValueKind,
    load_catalog,
    normalize_label,
)
from releasegate_core.enums import PackageType
from releasegate_core.evidence import Evidence
from releasegate_core.notation import SystemConfiguration, VoltageSystem
from releasegate_core.policy import Policy
from releasegate_core.records import Grounded, PackageRecords, PoRevision, SubmittalRevision
from releasegate_core.units import Quantity
from releasegate_rules.controlling import ControllingRecords, RevisionRef
from releasegate_rules.values import Reading, Value, read_value, relative_difference


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AttributeStatus(StrEnum):
    MATCH = "match"
    MISMATCH = "mismatch"
    MISSING = "missing"
    """Not stated on one side or both."""
    UNREADABLE = "unreadable"
    """Stated, but not readable as its kind, or stated twice with different values."""
    REVIEW = "review"
    """Free text that differs after normalizing; a person must judge it."""
    NOT_STATED = "not_stated"
    """Stated on neither side: the PO sets no requirement, so there is nothing to compare."""


UNRESOLVED_STATUSES = frozenset(
    {AttributeStatus.MISSING, AttributeStatus.UNREADABLE, AttributeStatus.REVIEW}
)


class MatchOutcome(StrEnum):
    MATCH = "match"
    MISMATCH = "mismatch"
    UNRESOLVED = "unresolved"


class ChangeKind(StrEnum):
    CHANGED = "changed"
    ADDED = "added"
    REMOVED = "removed"
    UNREADABLE = "unreadable"
    """One of the two revisions cannot be read, so whether it changed is unknown."""


class SideValue(_Model):
    """One side of a comparison: what a document states for one attribute."""

    doc_id: str
    revision: str
    text: str | None = None
    """The stated text, as extracted."""
    value: str | None = None
    """The normalized value, written canonically."""
    evidence: Evidence | None = None
    confidence: float = 1.0
    """Extraction confidence of the stated text."""
    problem: str | None = None

    @property
    def stated(self) -> bool:
        return self.text is not None


class AttributeComparison(_Model):
    key: str
    label: str
    kind: ValueKind
    mode: ComparisonMode
    release_critical: bool
    status: AttributeStatus
    po: SideValue
    submittal: SideValue
    detail: str

    @property
    def evidence(self) -> list[Evidence]:
        return [s.evidence for s in (self.po, self.submittal) if s.evidence is not None]


class PoChange(_Model):
    """An attribute that differs between the PO in effect at approval and the controlling PO."""

    key: str
    label: str
    release_critical: bool
    kind: ChangeKind
    before: SideValue
    after: SideValue
    covered: bool
    """The approved submittal already shows the new value."""
    blocking: bool
    """A release-critical change the approval does not cover."""
    detail: str

    @property
    def evidence(self) -> list[Evidence]:
        return [s.evidence for s in (self.before, self.after) if s.evidence is not None]


class ConfigurationMatch(_Model):
    """Output of tool 3 for one package as of one moment."""

    project_id: str
    package_id: str
    package_type: PackageType
    as_of: AwareDatetime
    catalog_version: int
    po: RevisionRef | None = None
    """The controlling PO revision."""
    submittal: RevisionRef | None = None
    """The reviewed (approved) submittal revision."""
    approval_date: date | None = None
    approval_evidence: Evidence | None = None
    po_at_approval: RevisionRef | None = None
    """The PO revision in effect on the approval date."""
    changes_checked: bool = False
    comparisons: list[AttributeComparison] = Field(default_factory=list[AttributeComparison])
    changes_after_approval: list[PoChange] = Field(default_factory=list[PoChange])
    problems: list[str] = Field(default_factory=list[str])
    """Why the comparison, or the check for later changes, could not run in full."""

    @property
    def critical(self) -> list[AttributeComparison]:
        return [c for c in self.comparisons if c.release_critical]

    @property
    def critical_mismatches(self) -> list[AttributeComparison]:
        return [c for c in self.critical if c.status is AttributeStatus.MISMATCH]

    @property
    def critical_unresolved(self) -> list[AttributeComparison]:
        return [c for c in self.critical if c.status in UNRESOLVED_STATUSES]

    @property
    def compared(self) -> list[AttributeComparison]:
        """Release-critical attributes stated on both sides."""
        return [c for c in self.critical if c.po.stated and c.submittal.stated]

    @property
    def blocking_changes(self) -> list[PoChange]:
        return [c for c in self.changes_after_approval if c.blocking]

    @property
    def outcome(self) -> MatchOutcome:
        if self.po is None or self.submittal is None:
            return MatchOutcome.UNRESOLVED
        if self.critical_mismatches or self.blocking_changes:
            return MatchOutcome.MISMATCH
        if self.critical_unresolved or not self.compared:
            return MatchOutcome.UNRESOLVED
        return MatchOutcome.MATCH


# --- Reading one side -----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Side:
    view: SideValue
    value: Value | None


def _statements(record: PoRevision | SubmittalRevision, key: str) -> list[Grounded[str]]:
    found: list[Grounded[str]] = []
    if key in record.attributes:
        found.append(record.attributes[key])
    if isinstance(record, PoRevision):
        found += [line.attributes[key] for line in record.lines if key in line.attributes]
    return found


def _side(spec: AttributeSpec, record: PoRevision | SubmittalRevision) -> _Side:
    base: dict[str, Any] = {"doc_id": record.doc_id, "revision": record.revision.value}
    statements = _statements(record, spec.key)
    if not statements:
        return _Side(SideValue(**base), None)
    first = statements[0]
    base["confidence"] = min(s.confidence for s in statements)
    readings: list[Reading] = [read_value(spec, s.value) for s in statements]
    broken = next((r for r in readings if r.problem), None)
    if broken is not None:
        view = SideValue(**base, text=first.value, evidence=first.evidence, problem=broken.problem)
        return _Side(view, None)
    values = {_key(r.value) for r in readings}
    if len(values) > 1:
        shown = ", ".join(sorted({r.display for r in readings}))
        problem = f"revision {record.revision.value} states {spec.label.lower()} twice: {shown}"
        return _Side(
            SideValue(**base, text=first.value, evidence=first.evidence, problem=problem), None
        )
    reading = readings[0]
    view = SideValue(**base, text=first.value, value=reading.display, evidence=first.evidence)
    return _Side(view, reading.value)


def _key(value: Value | None) -> object:
    """A hashable form of a value for detecting two different statements."""
    if isinstance(value, Quantity):
        return (value.unit, value.value)
    if isinstance(value, VoltageSystem):
        return _voltage_parts(value)
    return value


# --- Comparing values -----------------------------------------------------------------


def _configuration(system: VoltageSystem) -> SystemConfiguration | None:
    if system.configuration is not None:
        return system.configuration
    return SystemConfiguration.WYE if system.line_to_neutral is not None else None


def _voltage_parts(
    system: VoltageSystem,
) -> tuple[Decimal, Decimal | None, SystemConfiguration | None]:
    neutral = system.line_to_neutral.value if system.line_to_neutral else None
    return (system.line_to_line.value, neutral, _configuration(system))


def _compare_voltage(required: VoltageSystem, offered: VoltageSystem) -> AttributeStatus:
    """Every component the PO states must be stated, equal, by the submittal."""
    need = _voltage_parts(required)
    have = _voltage_parts(offered)
    for wanted, shown in zip(need, have, strict=True):
        if wanted is None:
            continue
        if shown is None:
            return AttributeStatus.REVIEW
        if wanted != shown:
            return AttributeStatus.MISMATCH
    return AttributeStatus.MATCH


def _same_text(a: str, b: str) -> bool:
    left, right = normalize_label(a), normalize_label(b)
    return left == right or sorted(left.split()) == sorted(right.split())


def _number(value: Value) -> Decimal | None:
    if isinstance(value, Quantity):
        return value.value
    if isinstance(value, int):
        return Decimal(value)
    return None


def _compare(spec: AttributeSpec, required: Value, offered: Value) -> AttributeStatus:
    match spec.mode:
        case ComparisonMode.EXACT:
            if isinstance(required, VoltageSystem) and isinstance(offered, VoltageSystem):
                return _compare_voltage(required, offered)
            if spec.kind is ValueKind.TEXT and isinstance(required, str):
                if isinstance(offered, str) and _same_text(required, offered):
                    return AttributeStatus.MATCH
                return AttributeStatus.REVIEW
            same = _key(required) == _key(offered)
            return AttributeStatus.MATCH if same else AttributeStatus.MISMATCH
        case ComparisonMode.SET_EQUAL:
            return AttributeStatus.MATCH if required == offered else AttributeStatus.MISMATCH
        case ComparisonMode.AT_LEAST | ComparisonMode.AT_MOST | ComparisonMode.TOLERANCE:
            need, have = _number(required), _number(offered)
            if need is None or have is None:
                return AttributeStatus.UNREADABLE
            inside = _within(spec, need, have)
            return AttributeStatus.MATCH if inside else AttributeStatus.MISMATCH


def _within(spec: AttributeSpec, need: Decimal, have: Decimal) -> bool:
    if spec.mode is ComparisonMode.AT_LEAST:
        return have >= need
    if spec.mode is ComparisonMode.AT_MOST:
        return have <= need
    tolerance = spec.tolerance
    if tolerance is None:  # the catalog loader rejects this; never treat it as a match
        return False
    if tolerance.absolute is not None:
        return abs(have - need) <= tolerance.absolute
    assert tolerance.relative_percent is not None
    return relative_difference(have, need) <= tolerance.relative_percent


_MODE_WORDS = {
    ComparisonMode.AT_LEAST: "needs at least",
    ComparisonMode.AT_MOST: "allows at most",
}


def _shown(side: SideValue) -> str:
    if side.value is not None:
        return side.value
    if side.text is not None:
        return repr(side.text)
    return "not stated"


def _detail(
    spec: AttributeSpec, status: AttributeStatus, po: SideValue, sub: SideValue, earlier: str
) -> str:
    left = f"PO Rev {po.revision} = {_shown(po)}"
    right = f"approved submittal Rev {sub.revision} = {_shown(sub)}"
    words = _MODE_WORDS.get(spec.mode)
    if words is not None and status is not AttributeStatus.MISSING:
        left = f"PO Rev {po.revision} {words} {_shown(po)}"
    if spec.mode is ComparisonMode.TOLERANCE and spec.tolerance is not None:
        allowed = spec.tolerance.relative_percent or spec.tolerance.absolute
        unit = "%" if spec.tolerance.relative_percent is not None else ""
        left += f" (tolerance {allowed}{unit})"
    problems = "; ".join(p for p in (po.problem, sub.problem) if p)
    note = {
        AttributeStatus.MATCH: "",
        AttributeStatus.MISMATCH: "",
        AttributeStatus.MISSING: "",
        AttributeStatus.NOT_STATED: "",
        AttributeStatus.UNREADABLE: f" ({problems})" if problems else "",
        AttributeStatus.REVIEW: " (the wording differs; a person must judge whether it "
        "meets the requirement)",
    }[status]
    return f"{spec.label} {status.value}: {left}; {right}{note}{earlier}"


def _compare_sides(
    spec: AttributeSpec, critical: bool, po: _Side, sub: _Side, earlier: _Side | None
) -> AttributeComparison:
    restated = earlier is not None and earlier.view.stated
    if not po.view.stated and not sub.view.stated and not restated:
        status = AttributeStatus.NOT_STATED
    elif not po.view.stated or not sub.view.stated:
        status = AttributeStatus.MISSING
    elif po.value is None or sub.value is None:
        status = AttributeStatus.UNREADABLE
    else:
        status = _compare(spec, po.value, sub.value)
    note = ""
    if earlier is not None and not po.view.stated and earlier.view.stated:
        note = (
            f"; PO Rev {earlier.view.revision} stated {_shown(earlier.view)}, "
            f"but controlling Rev {po.view.revision} does not restate it"
        )
    return AttributeComparison(
        key=spec.key,
        label=spec.label,
        kind=spec.kind,
        mode=spec.mode,
        release_critical=critical,
        status=status,
        po=po.view,
        submittal=sub.view,
        detail=_detail(spec, status, po.view, sub.view, note),
    )


# --- Changes after approval -----------------------------------------------------------


def _approval(controlling: ControllingRecords) -> tuple[date, Evidence] | None:
    dated = [s.stamp_date for s in controlling.submittal.stamps if s.stamp_date is not None]
    if not dated:
        return None
    first = min(dated, key=lambda g: g.value)
    return first.value, first.evidence


def _in_effect(chain: Sequence[PoRevision], day: date) -> tuple[PoRevision | None, str | None]:
    undated = [r.revision.value for r in chain if r.revision_date is None]
    if undated:
        return None, (
            "changes after approval were not checked: PO revision "
            + ", ".join(undated)
            + " has no date"
        )
    candidates = [
        r
        for r in chain
        if r.revision_date is not None
        and r.revision_date.value <= day
        and not (r.executed is not None and r.executed.value is False)
    ]
    return (candidates[-1] if candidates else None), None


def _change(
    spec: AttributeSpec, critical: bool, before: _Side, after: _Side, direct: AttributeStatus
) -> PoChange | None:
    if not before.view.stated and not after.view.stated:
        return None
    if before.view.stated and after.view.stated:
        if before.value is None or after.value is None:
            kind = ChangeKind.UNREADABLE
        elif spec.kind is ValueKind.TEXT and isinstance(before.value, str):
            if isinstance(after.value, str) and _same_text(before.value, after.value):
                return None
            kind = ChangeKind.CHANGED
        elif _key(before.value) == _key(after.value):
            return None
        else:
            kind = ChangeKind.CHANGED
    else:
        kind = ChangeKind.ADDED if after.view.stated else ChangeKind.REMOVED
    covered = direct is AttributeStatus.MATCH
    blocking = critical and kind in {ChangeKind.CHANGED, ChangeKind.ADDED} and not covered
    words = {
        ChangeKind.CHANGED: f"changed from {_shown(before.view)} to {_shown(after.view)}",
        ChangeKind.ADDED: f"added as {_shown(after.view)}",
        ChangeKind.REMOVED: f"removed (was {_shown(before.view)})",
        ChangeKind.UNREADABLE: "may have changed, but a revision cannot be read",
    }[kind]
    if not critical:
        effect = "not release-critical, noted only"
    elif covered:
        effect = "the approved submittal already shows the new value"
    elif blocking:
        effect = "release-critical and not covered by the approval; re-approval is required"
    else:
        effect = "release-critical; see the attribute comparison"
    return PoChange(
        key=spec.key,
        label=spec.label,
        release_critical=critical,
        kind=kind,
        before=before.view,
        after=after.view,
        covered=covered,
        blocking=blocking,
        detail=f"{spec.label} {words} by PO Rev {after.view.revision} after approval; {effect}",
    )


# --- Tool 3 ---------------------------------------------------------------------------


def _ref(record: PoRevision | SubmittalRevision) -> RevisionRef:
    return RevisionRef(
        doc_id=record.doc_id,
        revision=record.revision.value,
        revision_date=record.revision_date.value if record.revision_date else None,
        evidence=record.revision.evidence,
    )


def _po_chain(records: PackageRecords, controlling: ControllingRecords) -> list[PoRevision]:
    """PO revisions oldest first, as tool 2 ordered them."""
    po = controlling.po
    if po.latest is None:
        return []
    by_id = {r.doc_id: r for r in records.po_revisions}
    chain = [by_id[ref.doc_id] for ref in po.superseded if ref.doc_id in by_id]
    return [*chain, po.latest]


def match_configuration(
    records: PackageRecords,
    controlling: ControllingRecords,
    policy: Policy,
    catalog: AttributeCatalog | None = None,
) -> ConfigurationMatch:
    """Tool 3 for one package: compare the controlling PO with the approved submittal."""
    catalog = catalog or load_catalog(records.package_type)
    base: dict[str, Any] = {
        "project_id": records.project_id,
        "package_id": records.package_id,
        "package_type": records.package_type,
        "as_of": records.as_of,
        "catalog_version": catalog.version,
    }
    po = controlling.po.controlling
    sub = controlling.submittal.reviewed
    problems: list[str] = []
    if po is None:
        problems.append("no executed PO revision is identified, so there is nothing to compare")
    if sub is None:
        problems.append("no submittal revision has a review stamp, so there is no approval")
    if po is None or sub is None:
        return ConfigurationMatch(
            **base,
            po=_ref(po) if po else None,
            submittal=_ref(sub) if sub else None,
            problems=problems,
        )

    chain = _po_chain(records, controlling)
    position = next((i for i, r in enumerate(chain) if r.doc_id == po.doc_id), None)
    up_to = chain[: position + 1] if position is not None else [po]
    approval = _approval(controlling)
    at_approval: PoRevision | None = None
    checked = False
    if approval is None:
        problems.append("changes after approval were not checked: no stamp date is readable")
    else:
        at_approval, problem = _in_effect(up_to, approval[0])
        if problem is not None:
            problems.append(problem)
        elif at_approval is None:
            problems.append(
                "changes after approval were not checked: the approval predates every "
                "executed PO revision on file"
            )
        else:
            checked = True

    comparisons: list[AttributeComparison] = []
    changes: list[PoChange] = []
    for spec in catalog.attributes:
        critical = policy.configuration.is_critical(
            records.package_type, spec.key, spec.release_critical
        )
        po_side, sub_side = _side(spec, po), _side(spec, sub)
        previous = next(
            (side for r in reversed(up_to[:-1]) if (side := _side(spec, r)).view.stated), None
        )
        comparison = _compare_sides(spec, critical, po_side, sub_side, previous)
        comparisons.append(comparison)
        if at_approval is not None and at_approval.doc_id != po.doc_id:
            change = _change(spec, critical, _side(spec, at_approval), po_side, comparison.status)
            if change is not None:
                changes.append(change)

    return ConfigurationMatch(
        **base,
        po=_ref(po),
        submittal=_ref(sub),
        approval_date=approval[0] if approval else None,
        approval_evidence=approval[1] if approval else None,
        po_at_approval=_ref(at_approval) if at_approval is not None else None,
        changes_checked=checked,
        comparisons=comparisons,
        changes_after_approval=changes,
        problems=problems,
    )


__all__ = [
    "AttributeComparison",
    "AttributeStatus",
    "ChangeKind",
    "ConfigurationMatch",
    "MatchOutcome",
    "PoChange",
    "SideValue",
    "match_configuration",
]
