"""Neo4j connection settings, read from ``RG_NEO4J_*`` environment variables."""

from __future__ import annotations

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class GraphSettings(BaseSettings):
    """Where the evidence graph lives. The graph is optional: with neither a URI nor a
    host set, :meth:`url` is ``None`` and graph endpoints answer 503."""

    model_config = SettingsConfigDict(env_prefix="RG_", extra="ignore")

    neo4j_uri: str | None = Field(
        default=None, description="Full Bolt URI, for example bolt://localhost:7687."
    )
    neo4j_host: str | None = Field(
        default=None,
        description="Host name alone, as a platform hands it out; used with neo4j_port.",
    )
    neo4j_port: int = Field(default=7687, ge=1, le=65535)
    neo4j_user: str = "neo4j"
    neo4j_password: SecretStr | None = None
    neo4j_database: str = "neo4j"

    def neo4j_url(self) -> str | None:
        if self.neo4j_uri:
            return self.neo4j_uri
        if self.neo4j_host:
            return f"bolt://{self.neo4j_host}:{self.neo4j_port}"
        return None


__all__ = ["GraphSettings"]
