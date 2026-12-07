"""The ``/v1`` API surface (SPEC §13).

FastAPI copies routes when a router is included, so routes added to a router after
``app.include_router`` never appear. Each endpoint group therefore lives in its own
module with its own ``APIRouter``, and :func:`build_v1_router` includes them all when
the app is built: document ingestion (RG-043), one-call package assessment, the
sandbox's sample packages (RG-207), the evidence graph (RG-118), release readiness over
a records snapshot (RG-055), hand-off translation (RG-201), drafts (RG-101), the release
calendar (RG-203), the release window (RG-057), priority (RG-059), lead-time ranges
(RG-208), projects and documents (RG-062), decisions (RG-064) and run metrics (RG-067).
"""

from __future__ import annotations

from fastapi import APIRouter

from releasegate_api import (
    assess,
    calendar,
    drafts,
    executive_brief,
    graph,
    ingest,
    lead_time,
    priority,
    readiness,
    release_evidence,
    release_window,
    revision_comparison,
    samples,
    translate,
)

API_PREFIX = "/v1"


def build_v1_router() -> APIRouter:
    router = APIRouter(prefix=API_PREFIX)
    router.include_router(ingest.router)
    router.include_router(assess.router)
    router.include_router(samples.router)
    router.include_router(graph.router)
    router.include_router(readiness.router)
    router.include_router(translate.router)
    router.include_router(drafts.router)
    router.include_router(calendar.router)
    router.include_router(revision_comparison.router)
    router.include_router(executive_brief.router)
    router.include_router(release_evidence.router)
    router.include_router(release_window.router)
    router.include_router(priority.router)
    router.include_router(lead_time.router)
    return router
