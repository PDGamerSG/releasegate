"""Record-and-replay of model responses, so tests and evaluation runs never need the API.

A cassette is one JSON file per request, named by the sha256 of the request's canonical
JSON: the model, system prompt, messages, output schema and settings. The same request
always finds the same cassette, and any change to the prompt, the document text or the
schema is a different request that must be recorded again. A cassette keeps the response
text, stop reason, token counts and the latency measured when it was recorded.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from releasegate_docai.llm.errors import CassetteMissingError
from releasegate_docai.llm.prices import TokenCounts

CASSETTE_SCHEMA = "releasegate-cassette/1"

__all__ = ["Cassette", "CassetteMissingError", "CassetteStore", "RawResponse", "request_key"]


def request_key(params: dict[str, Any]) -> str:
    """sha256 of the request's canonical JSON."""
    canonical = json.dumps(params, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class RawResponse(BaseModel):
    """What the client needs from one model response."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model: Annotated[str, Field(min_length=1)]
    text: str
    stop_reason: str | None
    tokens: TokenCounts


class Cassette(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    schema_: Literal["releasegate-cassette/1"] = Field(default=CASSETTE_SCHEMA, alias="schema")
    key: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    purpose: str | None = None
    response: RawResponse
    latency_ms: Annotated[int, Field(ge=0)]


class CassetteStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path_for(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def load(self, key: str) -> Cassette:
        path = self.path_for(key)
        if not path.exists():
            raise CassetteMissingError(
                f"no recorded response {key[:12]} under {self.root}; "
                "record it with RG_LLM_MODE=record"
            )
        return Cassette.model_validate_json(path.read_text(encoding="utf-8"))

    def save(self, cassette: Cassette) -> Path:
        path = self.path_for(cassette.key)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = cassette.model_dump_json(by_alias=True, indent=2) + "\n"
        partial = path.with_suffix(".part")
        partial.write_text(text, encoding="utf-8")
        partial.replace(path)
        return path
