# syntax=docker/dockerfile:1
# ReleaseGate REST API. Build from the repository root:
#
#   docker build -f apps/api/Dockerfile -t releasegate-api .
#
# The image installs the API package and the workspace packages it imports, the same
# set Render installs with `uv sync --package releasegate-api`. It runs as an
# unprivileged user, serves on RG_API_PORT (8000) and writes uploads to
# RG_STORAGE_DIR only. Migrations and the evidence graph sync are separate commands:
#
#   python -m releasegate_core.db.migrate upgrade
#   python -m releasegate_graph sync data/synthetic --wait 60

ARG PYTHON_IMAGE=python:3.12-slim-trixie
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.12.13

FROM ${UV_IMAGE} AS uv

# The workspace manifests alone, so the dependency layer below is rebuilt only when a
# manifest or the lockfile changes, not on every source edit.
FROM ${PYTHON_IMAGE} AS manifests
WORKDIR /src
COPY packages ./packages
COPY apps/api ./apps/api
COPY apps/mcp ./apps/mcp
COPY apps/worker ./apps/worker
RUN find packages apps -name pyproject.toml -exec install -D -m 0644 {} /out/{} \;

FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
COPY --from=manifests /out/ ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-workspace --package releasegate-api
# Every package, not only today's dependencies of the API, so a new workspace
# dependency needs no change here. Workspace packages are installed editable: the
# document AI package reads its prompts relative to its source folder.
COPY packages ./packages
COPY apps/api ./apps/api
COPY apps/worker ./apps/worker
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package releasegate-api \
 && python -m compileall -q -j 0 packages apps

FROM ${PYTHON_IMAGE} AS runtime
# Debian security fixes published since the base image was built, and Tesseract for
# the scanned and faxed pages that have no text layer (RG-038).
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 releasegate \
 && useradd --system --uid 10001 --gid releasegate --create-home \
        --home-dir /home/releasegate --shell /usr/sbin/nologin releasegate \
 && install -d -o releasegate -g releasegate -m 0750 /var/lib/releasegate/objects
WORKDIR /app
# Root owns the code; the service user can read it but not change it.
COPY --from=build /app /app
# The synthetic projects the graph sync projects, and the release policies.
COPY policies ./policies
COPY data/synthetic ./data/synthetic
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    RG_API_HOST=0.0.0.0 \
    RG_API_PORT=8000 \
    RG_STORAGE_BACKEND=local \
    RG_STORAGE_DIR=/var/lib/releasegate/objects \
    RG_POLICIES_DIR=/app/policies \
    RG_CORPUS_DIR=/app/data/synthetic
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=5 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('RG_API_PORT', '8000')}/healthz\", timeout=4)"]
CMD ["python", "-m", "releasegate_api"]
