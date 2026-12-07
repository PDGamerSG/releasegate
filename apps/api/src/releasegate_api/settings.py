"""API settings, read from ``RG_`` environment variables (see ``.env.example``).

The database and object-storage settings come from :class:`CoreSettings`, so the API,
the worker and the MCP server always agree on where data lives.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import NoDecode

from releasegate_api.sarvam import SarvamModel
from releasegate_core.settings import CoreSettings
from releasegate_graph.settings import GraphSettings

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class ApiSettings(CoreSettings, GraphSettings):
    """Settings of the REST service. Each field maps to an ``RG_`` variable. The Neo4j
    fields come from :class:`GraphSettings`; without them the graph routes answer 503.
    Without ``RG_SARVAM_API_KEY`` the translation routes answer 503."""

    api_host: str = Field(
        default="127.0.0.1",
        description="Interface to bind. Containers set 0.0.0.0.",
    )
    api_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"],
        description="Browser origins allowed to call the API, comma-separated in the environment.",
    )
    log_level: LogLevel = "INFO"
    executive_brief_enabled: bool = False
    release_evidence_enabled: bool = False
    revision_comparison_enabled: bool = False
    policies_dir: Path = Field(
        default=Path("policies"),
        description="Folder of per-project release policies, one <project>.yaml each. "
        "POST /v1/readiness decides under the policy of the records' project.",
    )
    corpus_dir: Path = Field(
        default=Path("data/synthetic"),
        description="Folder of the synthetic projects. GET /v1/samples offers their "
        "packages to the sandbox.",
    )
    readiness_timeout_s: int = Field(
        default=3,
        ge=1,
        le=30,
        description="Connect and read timeout of each readiness check, in seconds.",
    )

    sarvam_api_key: SecretStr | None = Field(
        default=None,
        description="Sarvam API key for hand-off translation. Without it, /v1/translate "
        "answers 503.",
    )
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_model: SarvamModel = "mayura:v1"
    sarvam_timeout_s: float = Field(default=15.0, gt=0, le=60)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("sarvam_api_key", mode="before")
    @classmethod
    def _empty_key_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value


@cache
def get_api_settings() -> ApiSettings:
    return ApiSettings()
