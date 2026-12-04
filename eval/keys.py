"""Answer keys: what a person who read the documents expects the decision to be.

An answer key is written for one package (a *case*) by someone looking only at the
documents a user would upload. It records the expected release status, the rules the
author expects to fail or stay unresolved, the role that must act on a hand-off, and the
range of latest release dates the author accepts. Keys are frozen before an evaluation
run (:mod:`eval.freeze`) and compared with the product's envelopes afterwards.

Keys live in ``data/answer_keys/<PROJECT>/<TAG>.json``. Product code never reads them
(``tests/test_product_boundaries.py``).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.enums import DecisionStatus, Role, RuleId

KEY_SCHEMA = "releasegate-answer-key/1"
KEY_SUFFIX = ".json"

ProjectCode = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9]*$")]
PackageTag = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$")]
AuthorId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]

HANDOFF_STATUSES = frozenset({DecisionStatus.BLOCKED, DecisionStatus.NEEDS_HUMAN})
"""Statuses that must name the role that acts next (AGENTS.md §2.5)."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DateRange(_Model):
    """Inclusive range of acceptable dates."""

    earliest: date
    latest: date

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.latest < self.earliest:
            raise ValueError("latest is before earliest")
        return self

    def contains(self, day: date) -> bool:
        return self.earliest <= day <= self.latest


class DocumentRef(_Model):
    """One document the author read, as the manifest lists it."""

    path: Annotated[str, Field(min_length=1)]
    """Path relative to the documents root, for example ``ALPHA/SWGR-A/T-0158.pdf``."""
    sha256: Sha256


class AnswerKey(_Model):
    schema_: Literal["releasegate-answer-key/1"] = Field(default=KEY_SCHEMA, alias="schema")
    synthetic: Literal[True] = True
    project: ProjectCode
    package_tag: PackageTag
    as_of: date
    expected_status: DecisionStatus
    failing_rules: list[RuleId] = Field(default_factory=list[RuleId])
    """Rules the author expects to fail on the evidence."""
    unresolved_rules: list[RuleId] = Field(default_factory=list[RuleId])
    """Rules the author expects to stay unresolved for lack of clear evidence."""
    handoff_role: Role | None = None
    """The role that must act when the status is ``blocked`` or ``needs_human``."""
    release_date_range: DateRange | None = None
    """Acceptable values of the latest release date, when the documents determine one."""
    rationale: Annotated[str, Field(min_length=1, max_length=2000)]
    author: AuthorId
    written_on: date
    documents: Annotated[list[DocumentRef], Field(min_length=1)]

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    @property
    def case_id(self) -> str:
        return f"{self.project}/{self.package_tag}"

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if len(set(self.failing_rules)) != len(self.failing_rules):
            raise ValueError("failing_rules lists a rule twice")
        if len(set(self.unresolved_rules)) != len(self.unresolved_rules):
            raise ValueError("unresolved_rules lists a rule twice")
        if set(self.failing_rules) & set(self.unresolved_rules):
            raise ValueError("a rule cannot both fail and be unresolved")
        status = self.expected_status
        if status is DecisionStatus.BLOCKED and not self.failing_rules:
            raise ValueError("a blocked key names at least one failing rule")
        if status is DecisionStatus.NEEDS_HUMAN:
            if self.failing_rules:
                raise ValueError("a needs_human key has no failing rules; use blocked")
            if not self.unresolved_rules:
                raise ValueError("a needs_human key names at least one unresolved rule")
        if status is DecisionStatus.READY and (self.failing_rules or self.unresolved_rules):
            raise ValueError("a ready key has no failing or unresolved rules")
        if status in HANDOFF_STATUSES and self.handoff_role is None:
            raise ValueError(f"a {status.value} key names the hand-off role")
        if status is DecisionStatus.READY and self.handoff_role is not None:
            raise ValueError("a ready key has no hand-off")
        paths = [d.path for d in self.documents]
        if len(set(paths)) != len(paths):
            raise ValueError("documents lists a file twice")
        prefix = f"{self.project}/"
        if not all(p.startswith(prefix) for p in paths):
            raise ValueError(f"every document must sit under {prefix}")
        return self


def key_path(root: Path, project: str, tag: str) -> Path:
    return root / project / f"{tag}{KEY_SUFFIX}"


def load_key(path: Path) -> AnswerKey:
    return AnswerKey.model_validate_json(path.read_text(encoding="utf-8"))


def dump_key(key: AnswerKey) -> str:
    """Canonical JSON for a key: stable field order, two-space indent, final newline."""
    return key.model_dump_json(by_alias=True, indent=2, exclude_none=False) + "\n"


def write_key(root: Path, key: AnswerKey) -> Path:
    path = key_path(root, key.project, key.package_tag)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_key(key), encoding="utf-8")
    return path


def key_files(root: Path) -> list[Path]:
    """Every key file under ``root``, in a stable order."""
    return sorted(p for p in root.glob(f"*/*{KEY_SUFFIX}") if p.is_file())
