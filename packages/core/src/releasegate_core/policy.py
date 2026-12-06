"""Per-project release policy (policy as code, SPEC §6).

A policy holds every project-specific choice the rules need: which review notes block
release, which roles must approve each package type, whether "For Record Only" permits
release, commercial prerequisites, early-release authority, the calendars and buffers of
the release window, and priority weights.

Unknown keys are rejected, so a typo never silently falls back to a default. Defaults are
the safe choice: notes of an unknown category block, "For Record Only" does not permit
release, and an unstated week type in a quote leads to ``needs_human``.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator

from releasegate_core.enums import DocType, EvidenceKind, PackageType, Role, WeekType
from releasegate_core.evidence import Evidence
from releasegate_core.yaml_loader import YamlLoadError, load_yaml_model_with_lines

POLICY_SCHEMA = "releasegate-policy/1"

NonNegativeDays = Annotated[int, Field(ge=0, le=3650)]


class _Section(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class NoteCategory(_Section):
    """Review-note categories decide whether a note blocks release.

    A model may propose a category; the policy decides what the category means.
    """

    blocking: frozenset[str] = frozenset(
        {"configuration", "rating", "dimensional", "safety", "coordination", "code"}
    )
    non_blocking: frozenset[str] = frozenset({"documentation", "editorial", "nameplate"})

    @model_validator(mode="after")
    def _disjoint(self) -> Self:
        overlap = self.blocking & self.non_blocking
        if overlap:
            raise ValueError(f"categories both blocking and non-blocking: {sorted(overlap)}")
        return self


class NotePolicy(_Section):
    categories: NoteCategory = NoteCategory()
    unknown_category_blocks: Literal[True] = True
    """A note whose category cannot be decided always blocks. Not configurable."""
    blocking_keywords: frozenset[str] = frozenset()
    """A note containing any of these words blocks, whatever its category."""
    non_blocking_keywords: frozenset[str] = frozenset()
    closure_roles: Annotated[list[Role], Field(min_length=1)] = [Role.ENGINEER_OF_RECORD]
    """Roles whose written confirmation can close a release-blocking note."""


class ApprovalPolicy(_Section):
    required_roles: Annotated[list[Role], Field(min_length=1)] = [Role.ENGINEER_OF_RECORD]
    """Roles whose approval every package needs."""
    required_roles_ofci: Annotated[list[Role], Field(min_length=1)] = [
        Role.ENGINEER_OF_RECORD,
        Role.OWNER_REPRESENTATIVE,
    ]
    """Roles whose approval owner-furnished (OFCI) packages need."""
    required_roles_by_type: dict[PackageType, list[Role]] = Field(
        default_factory=dict[PackageType, list[Role]]
    )
    """Overrides ``required_roles`` for a package type."""
    for_record_only_permits_release: bool = False

    def roles_for(self, package_type: PackageType, ofci: bool) -> list[Role]:
        if ofci:
            return list(self.required_roles_ofci)
        return list(self.required_roles_by_type.get(package_type, self.required_roles))


class CommercialPolicy(_Section):
    """R8 prerequisites. Both are off unless the project turns them on."""

    require_confirmed_price: bool = False
    require_deposit: bool = False


class EarlyReleasePolicy(_Section):
    allowed: bool = True
    authorized_roles: Annotated[list[Role], Field(min_length=1)] = [Role.OWNER_REPRESENTATIVE]
    """Roles that may authorize an early or partial release (R9)."""


class ConfigurationPolicy(_Section):
    critical_overrides: dict[PackageType, dict[str, bool]] = Field(
        default_factory=dict[PackageType, dict[str, bool]]
    )
    """Per package type, attribute key to release-critical flag, overriding the catalog."""

    def is_critical(self, package_type: PackageType, key: str, catalog_default: bool) -> bool:
        return self.critical_overrides.get(package_type, {}).get(key, catalog_default)


class CalendarPolicy(_Section):
    name: Annotated[str, Field(min_length=1)]
    workdays: frozenset[Annotated[int, Field(ge=0, le=6)]] = frozenset({0, 1, 2, 3, 4})
    """Weekday numbers, Monday is 0."""
    holidays: frozenset[date] = frozenset()

    @field_validator("workdays")
    @classmethod
    def _some_workdays(cls, value: frozenset[int]) -> frozenset[int]:
        if not value:
            raise ValueError("a calendar needs at least one working day")
        return value


class WindowPolicy(_Section):
    site_buffer_days: NonNegativeDays
    """Receiving and inspection buffer before the required-on-site date."""
    default_transit_days: NonNegativeDays | None = None
    """Used only when the quote is silent, and always labeled as an assumption."""
    review_cycle_days: NonNegativeDays
    """Days for one resubmittal review cycle."""
    week_type_when_unstated: WeekType | None = None
    """``None`` means a quote that does not say calendar or working weeks needs a human."""
    action_lead_days: NonNegativeDays = 2
    """An action is due this many working days before the date it protects."""
    factory_calendar: CalendarPolicy
    site_calendar: CalendarPolicy

    @field_validator("week_type_when_unstated")
    @classmethod
    def _not_unstated(cls, value: WeekType | None) -> WeekType | None:
        if value is WeekType.UNSTATED:
            raise ValueError("week_type_when_unstated must be calendar, working, or null")
        return value


class PriorityPolicy(_Section):
    cost_of_delay_per_day_usd: Annotated[Decimal, Field(ge=0)] | None = None
    by_package_usd: dict[str, Annotated[Decimal, Field(ge=0)]] = Field(
        default_factory=dict[str, Decimal]
    )

    def cost_of_delay(self, package_id: str) -> Decimal | None:
        return self.by_package_usd.get(package_id, self.cost_of_delay_per_day_usd)


class ConfidencePolicy(_Section):
    min_ocr_confidence: Annotated[float, Field(ge=0, le=1)] = 0.85
    """OCR words below this confidence are not trusted for decisions."""
    min_decision_confidence: Annotated[float, Field(ge=0, le=1)] = 0.6
    """A ready verdict below this confidence becomes needs_human."""


DEFAULT_PRECEDENCE: list[DocType] = [
    DocType.CONTRACT,
    DocType.ADDENDUM,
    DocType.PURCHASE_ORDER,
    DocType.SUBMITTAL,
]


class Policy(BaseModel):
    """The release policy of one project."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    schema_version: Literal["releasegate-policy/1"] = Field(alias="schema")
    project_id: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9_-]*$")]
    project_name: Annotated[str, Field(min_length=1)]
    synthetic: bool
    timezone: str
    notes: NotePolicy = NotePolicy()
    approvals: ApprovalPolicy = ApprovalPolicy()
    commercial: CommercialPolicy = CommercialPolicy()
    early_release: EarlyReleasePolicy = EarlyReleasePolicy()
    configuration: ConfigurationPolicy = ConfigurationPolicy()
    window: WindowPolicy
    priority: PriorityPolicy = PriorityPolicy()
    confidence: ConfidencePolicy = ConfidencePolicy()
    precedence: Annotated[list[DocType], Field(min_length=1)] = DEFAULT_PRECEDENCE
    """Contract order of precedence, highest first."""
    source: str | None = None
    """Where the policy was loaded from, used when citing it."""
    _lines: dict[str, int] = PrivateAttr(default_factory=dict[str, int])

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown IANA time zone {value!r}") from exc
        return value

    @field_validator("precedence")
    @classmethod
    def _no_repeats(cls, value: list[DocType]) -> list[DocType]:
        if len(set(value)) != len(value):
            raise ValueError("precedence lists a document type twice")
        return value

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def lines(self) -> dict[str, int]:
        """The YAML line of each setting, by dotted path, as cited in evidence."""
        return dict(self._lines)

    def with_lines(self, lines: dict[str, int]) -> Policy:
        """This policy with its line index restored, for a policy read back from JSON
        (a stored input snapshot), so its citations name the same lines as before."""
        restored = self.model_copy()
        restored._lines = dict(lines)
        return restored

    def cite(self, path: str, quote: str, *, assumption: bool = False) -> Evidence:
        """Evidence pointing at one policy setting, such as ``window.site_buffer_days``.

        ``assumption=True`` marks a default used because the documents are silent.
        """
        line = self._lines.get(path)
        origin = self.source or f"policy:{self.project_id}"
        location = f"{origin}:{line}" if line is not None else origin
        return Evidence(
            kind=EvidenceKind.ASSUMPTION if assumption else EvidenceKind.POLICY,
            source=f"{location} {path}",
            quote=quote,
        )


class PolicyError(ValueError):
    """Raised when a policy file cannot be loaded. The message names file and line."""


def load_policy(path: Path, *, relative_to: Path | None = None) -> Policy:
    """Load a policy YAML file. Errors name the file and the offending line."""
    try:
        policy, index = load_yaml_model_with_lines(path, Policy)
    except YamlLoadError as exc:
        raise PolicyError(str(exc)) from exc
    shown = path.relative_to(relative_to) if relative_to is not None else path
    loaded = policy.model_copy(update={"source": shown.as_posix()})
    loaded._lines = index.dotted()  # pyright: ignore[reportPrivateUsage]
    return loaded
