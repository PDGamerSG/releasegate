"""Evaluation splits: which projects are dev, calibration and held-out, and who may key them.

The manifest is ``eval/splits.yaml``. Each project belongs to exactly one split. A split
marked ``independent_authors`` (the held-out split) only accepts keys whose author is not
listed in ``rules_authors``, the people who write rules code (AGENTS.md §3).
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal, Self, cast

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from eval.keys import AnswerKey, AuthorId, ProjectCode

SPLITS_FILE = Path(__file__).resolve().parent / "splits.yaml"
SplitName = Literal["dev", "calibration", "held_out"]


class Split(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: SplitName
    purpose: Annotated[str, Field(min_length=1)]
    projects: Annotated[list[ProjectCode], Field(min_length=1)]
    independent_authors: bool = False


class SplitManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    schema_: Literal["releasegate-splits/1"] = Field(alias="schema")
    synthetic: Literal[True]
    rules_authors: Annotated[list[AuthorId], Field(min_length=1)]
    splits: Annotated[list[Split], Field(min_length=1)]

    @model_validator(mode="after")
    def _disjoint(self) -> Self:
        names = [s.name for s in self.splits]
        if len(set(names)) != len(names):
            raise ValueError("a split is listed twice")
        projects = [p for s in self.splits for p in s.projects]
        repeated = sorted({p for p in projects if projects.count(p) > 1})
        if repeated:
            raise ValueError(f"projects in more than one split: {repeated}")
        if not any(s.independent_authors for s in self.splits):
            raise ValueError("one split must require independent authors")
        return self

    def split_of(self, project: str) -> Split | None:
        return next((s for s in self.splits if project in s.projects), None)

    def projects(self, name: SplitName) -> list[str]:
        for split in self.splits:
            if split.name == name:
                return list(split.projects)
        return []

    def problems(self, key: AnswerKey) -> list[str]:
        """Why ``key`` may not count in its split; empty when it may."""
        split = self.split_of(key.project)
        if split is None:
            return [f"{key.case_id}: project {key.project} is in no split"]
        if split.independent_authors and key.author in self.rules_authors:
            return [
                f"{key.case_id}: {split.name} keys must come from someone who does not write "
                f"rules code, but {key.author} does"
            ]
        return []


def load_splits(path: Path = SPLITS_FILE) -> SplitManifest:
    data = cast(dict[str, Any], yaml.safe_load(path.read_text(encoding="utf-8")))
    return SplitManifest.model_validate(data)
