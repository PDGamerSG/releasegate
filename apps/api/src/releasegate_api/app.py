"""The application factory.

``create_app`` takes its settings as an argument instead of reading globals, so tests
and the OpenAPI export build independent apps against any database.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from releasegate_api import health
from releasegate_api.problems import PROBLEM_RESPONSES, install_problem_handlers
from releasegate_api.request_id import HEADER, RequestIdMiddleware
from releasegate_api.resources import Resources
from releasegate_api.sarvam import SarvamClient
from releasegate_api.settings import ApiSettings, get_api_settings
from releasegate_api.v1 import build_v1_router
from releasegate_api.version import service_version
from releasegate_core.db.session import make_engine
from releasegate_graph.store import GraphStore

TITLE = "ReleaseGate API"
DESCRIPTION = (
    "Release-to-manufacture readiness for long-lead electrical equipment. Every decision "
    "endpoint returns the `releasegate/1.0` envelope, and every error is an RFC 9457 "
    "problem details document."
)


def _translator(settings: ApiSettings) -> SarvamClient | None:
    if settings.sarvam_api_key is None:
        return None
    return SarvamClient(
        settings.sarvam_api_key.get_secret_value(),
        model=settings.sarvam_model,
        base_url=settings.sarvam_base_url,
        timeout_s=settings.sarvam_timeout_s,
    )


def create_app(
    settings: ApiSettings | None = None, *, translator: SarvamClient | None = None
) -> FastAPI:
    """Build the API. ``settings`` defaults to the ``RG_`` environment. ``translator``
    replaces the Sarvam client the settings would make, for tests."""
    settings = settings or get_api_settings()
    resources = Resources(
        settings=settings,
        engine=make_engine(
            settings.database_url,
            echo=settings.database_echo,
            connect_timeout_s=settings.readiness_timeout_s,
        ),
        graph=GraphStore.from_settings(settings),
        translator=translator or _translator(settings),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            resources.engine.dispose()
            if resources.graph is not None:
                resources.graph.close()
            if resources.translator is not None:
                await resources.translator.aclose()

    app = FastAPI(
        title=TITLE,
        version=service_version(),
        description=DESCRIPTION,
        lifespan=lifespan,
        responses=PROBLEM_RESPONSES,
    )
    app.state.resources = resources
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[HEADER],
    )
    # Added last, so it runs first: every response, CORS preflights included, has an id.
    app.add_middleware(RequestIdMiddleware)
    install_problem_handlers(app)
    app.include_router(health.router)
    app.include_router(build_v1_router())
    return app
