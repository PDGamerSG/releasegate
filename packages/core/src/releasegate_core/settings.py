"""Runtime settings, read from environment variables (see ``.env.example``)."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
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

    @field_validator("database_url", mode="before")
    @classmethod
    def _psycopg_driver(cls, value: object) -> object:
        """Use the psycopg 3 driver for the bare URLs hosted Postgres hands out.

        Render, Neon and Heroku give ``postgres://`` or ``postgresql://`` URLs, which
        SQLAlchemy would open with psycopg2, a driver this project does not install.
        """
        if isinstance(value, str):
            for scheme in ("postgres://", "postgresql://"):
                if value.startswith(scheme):
                    return "postgresql+psycopg://" + value.removeprefix(scheme)
        return value


@cache
def get_settings() -> CoreSettings:
    return CoreSettings()
