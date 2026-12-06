"""Ask for missing printed spans and admit them through the grounding guard."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model

from releasegate_core.enums import ExtractionMethod
from releasegate_core.evidence import BBox
from releasegate_core.records import ExtractionIssue, Grounded
from releasegate_docai.dates import written_date
from releasegate_docai.extract.labels import normalize_label
from releasegate_docai.grounding import NOT_GROUNDED, GroundingReport, SourcePages, ground
from releasegate_docai.llm.client import LlmSettings, ModelClient, text_block
from releasegate_docai.llm.errors import ModelError
from releasegate_docai.llm.prompts import Prompt, PromptError, PromptRegistry
from releasegate_docai.tables import union_bbox

_CONFIG = ConfigDict(extra="forbid", strict=True)
_MODEL_READING_FACTOR = 0.95


class PrintedSpan(BaseModel):
    model_config = _CONFIG

    page: Annotated[int, Field(ge=1)]
    text: Annotated[str, Field(min_length=1, max_length=500)]


@dataclass(slots=True)
class FallbackValues:
    source: SourcePages
    issues: list[ExtractionIssue]
    report: GroundingReport
    proposed: dict[str, PrintedSpan]

    def get[T](
        self,
        name: str,
        parse: Callable[[str], T | None],
        *,
        full_line: bool = False,
        field: str | None = None,
        unit: str | None = None,
    ) -> Grounded[T] | None:
        proposal = self.proposed.get(name)
        if proposal is None:
            return None
        field = field or name
        printed = " ".join(proposal.text.split())
        region: BBox | None = None
        line_confidence = 1.0
        if full_line:
            # An unchecked option or a second trigger can share the proposed words.
            line = next(
                (
                    line
                    for page in self.source.pages
                    if page.number == proposal.page
                    for line in page.lines()
                    if printed == " ".join(w.text for w in line)
                ),
                None,
            )
            if line:
                region = union_bbox([w.bbox for w in line])
                line_confidence = min(w.confidence for w in line)
        match = ground(printed, printed, self.source, field, page=proposal.page, region=region)
        if isinstance(match, ExtractionIssue):
            self.report.record(field, kept=False)
            self.issues.append(match)
            return None
        present = region is not None if full_line else printed == match.evidence.quote
        value = parse(printed) if present else None
        self.report.record(field, kept=value is not None)
        if value is None:
            self.issues.append(
                ExtractionIssue(
                    doc_id=self.source.doc_id,
                    field=field,
                    reason=NOT_GROUNDED,
                    detail="the proposed span does not substantiate this field",
                    page=proposal.page,
                )
            )
            return None
        self.issues[:] = [
            i for i in self.issues if not (i.field in {name, field} and i.reason == "missing")
        ]
        return Grounded[T](
            value=value,
            unit=unit,
            confidence=min(match.confidence, line_confidence) * _MODEL_READING_FACTOR,
            evidence=match.evidence.model_copy(
                update={
                    "method": ExtractionMethod.MODEL_EXTRACTED,
                    "quote": printed,
                    "bbox": region or match.evidence.bbox,
                }
            ),
        )


@dataclass(frozen=True, slots=True)
class ExtractionFallback:
    client: ModelClient
    prompt: Prompt

    @classmethod
    def configured(cls, client: ModelClient | None) -> ExtractionFallback | None:
        try:
            settings = client.settings if client is not None else LlmSettings()
            if settings.llm_mode == "record":
                return None
            cassette_dir = client.store.root if client is not None else settings.cassette_dir
            if settings.llm_mode == "replay" and next(cassette_dir.glob("*/*.json"), None) is None:
                return None
            prompt = PromptRegistry().get("extract_missing_fields")
            return cls(client or ModelClient(settings), prompt)
        except (PromptError, OSError, ValidationError):
            return None

    def read(
        self,
        source: SourcePages,
        issues: list[ExtractionIssue],
        report: GroundingReport,
        kind: str,
        missing: Mapping[str, str],
        *,
        known: Mapping[str, str | None] | None = None,
    ) -> FallbackValues:
        values = FallbackValues(source, issues, report, {})
        if not missing:
            return values
        pages = [{"page": page.number, "text": page.text()} for page in source.pages if page.words]
        if not pages:
            return values
        schema_fields: dict[str, Any] = {
            name: (PrintedSpan | None, Field(default=None, description=description))
            for name, description in missing.items()
        }
        output = create_model("MissingFields", __config__=_CONFIG, **schema_fields)
        # A null or requested field in the context reads as "known to be absent" and
        # biases the model to return null for the very field it is asked to find.
        context = {k: v for k, v in (known or {}).items() if v is not None and k not in missing}
        payload = {"kind": kind, "known": context, "pages": pages}
        content = [text_block(json.dumps(payload, ensure_ascii=False))]
        try:
            if self.client.mode == "replay" and not self.client.has_cassette(
                self.prompt, content, output
            ):
                return values
            result = self.client.call(self.prompt, content=content, output=output)
        except (ModelError, TimeoutError, OSError, ValidationError):
            return values
        values.proposed = {
            name: proposal
            for name in missing
            if (proposal := cast("PrintedSpan | None", getattr(result.data, name))) is not None
        }
        return values


def missing_fields(
    fields: Mapping[str, str],
    existing: Mapping[str, object],
    issues: list[ExtractionIssue],
    *,
    prefix: str = "",
) -> dict[str, str]:
    """Allow a fallback for absent fields while preserving rejected/conflicting readings."""
    contested = {i.field for i in issues if i.reason != "missing"}
    return {
        name: description
        for name, description in fields.items()
        if existing.get(name) is None and prefix + name not in contested
    }


def identifier(text: str) -> str | None:
    return text if re.fullmatch(r"[\w][\w ./-]{0,79}", text) else None


def explicit_date(text: str) -> date | None:
    value = written_date(text)
    return value if isinstance(value, date) else None


def labelled_value(text: str) -> str:
    """The right side of the label separator in a complete printed line."""
    parts = re.split(r"[:|=]", text, maxsplit=1)
    return parts[1].strip() if len(parts) == 2 and parts[0].strip() else ""


def label_of(text: str) -> str:
    return normalize_label(re.split(r"[:|=]", text, maxsplit=1)[0])
