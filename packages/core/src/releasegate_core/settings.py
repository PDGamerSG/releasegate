"""Runtime settings, read from environment variables (see ``.env.example``)."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class CoreSettings(BaseSettings):
    """Settings shared by every service. Each field maps to an ``RG_`` variable."""

    model_config = SettingsConfigDict(env_prefix="RG_", extra="ignore")

    database_url: str = Field(
        default="postgresql+psycopg://releasegate:releasegate@localhost:55432/releasegate",
        description="SQLAlchemy URL of the Postgres database.",
    )
    database_echo: bool = False
    database_pool_size: int = Field(default=5, ge=1)

    storage_backend: Literal["local", "s3"] = "local"
    storage_dir: Path = Path(".data/objects")
    s3_endpoint_url: str | None = None
    s3_bucket: str = "releasegate"
    s3_access_key_id: str = "releasegate"
    s3_secret_access_key: SecretStr = SecretStr("releasegate-dev-only")
    s3_region: str = "us-east-1"


@cache
def get_settings() -> CoreSettings:
    return CoreSettings()
