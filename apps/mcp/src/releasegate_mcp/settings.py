"""MCP server settings, read from ``RG_`` environment variables (see ``.env.example``).

The Neo4j fields come from :class:`GraphSettings`, so the API and the MCP server read
the same graph. Paths are resolved against the working directory, which is the
repository root when the server is started with ``uv run``.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, SecretStr, field_validator

from releasegate_graph.settings import GraphSettings

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class McpSettings(GraphSettings):
    """Settings of the MCP server. Each field maps to an ``RG_`` variable."""

    revision_comparison_enabled: bool = False
    executive_brief_enabled: bool = False
    release_evidence_enabled: bool = False
    mcp_host: str = Field(
        default="127.0.0.1",
        description="Interface the streamable HTTP transport binds. Containers set 0.0.0.0.",
    )
    mcp_port: int = Field(default=8001, ge=1, le=65535)
    mcp_token: SecretStr | None = Field(
        default=None,
        description="Bearer token every HTTP request must carry. Required off localhost.",
    )
    policies_dir: Path = Field(
        default=Path("policies"),
        description="Folder of per-project release policies, one <project>.yaml each.",
    )
    corpus_dir: Path = Field(
        default=Path("data/synthetic"),
        description="Project folders the graph tools read when no Neo4j is configured.",
    )

    @field_validator("mcp_token", mode="before")
    @classmethod
    def _empty_token_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def local_only(self) -> bool:
        """Whether the HTTP transport listens on this machine alone."""
        return self.mcp_host in LOCAL_HOSTS


__all__ = ["LOCAL_HOSTS", "McpSettings"]
