"""The service name, and the version installed from package metadata."""

from __future__ import annotations

from functools import cache
from importlib import metadata

SERVICE_NAME = "releasegate-api"


@cache
def service_version() -> str:
    """The installed version of the API package; ``pyproject.toml`` is the single source."""
    return metadata.version(SERVICE_NAME)
