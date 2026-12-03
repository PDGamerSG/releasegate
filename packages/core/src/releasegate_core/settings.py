"""Runtime settings, read from environment variables (see ``.env.example``)."""

from __future__ import annotations

from functools import cache

from pydantic import Field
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


@cache
def get_settings() -> CoreSettings:
    return CoreSettings()
