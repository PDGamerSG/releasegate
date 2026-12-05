"""Long-lived resources one app instance owns, shared by every request.

``create_app`` builds them once and stores them on ``app.state``. Routes reach them
through :func:`get_resources`, so tests can build an app against any database without
touching module globals.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import Engine

from releasegate_api.sarvam import SarvamClient
from releasegate_api.settings import ApiSettings
from releasegate_graph.store import GraphStore


@dataclass(frozen=True, slots=True)
class Resources:
    settings: ApiSettings
    engine: Engine
    """Connection pool to ``RG_DATABASE_URL``. It connects lazily, on first use."""
    graph: GraphStore | None = None
    """The evidence graph in Neo4j, when ``RG_NEO4J_URI`` or ``RG_NEO4J_HOST`` is set. The
    driver connects lazily, on first use."""
    translator: SarvamClient | None = None
    """Hand-off translation through Sarvam, when ``RG_SARVAM_API_KEY`` is set."""


def get_resources(request: Request) -> Resources:
    """FastAPI dependency: the resources of the app serving this request."""
    resources = request.app.state.resources
    if not isinstance(resources, Resources):
        raise TypeError("app.state.resources is not set; build the app with create_app()")
    return resources
