# syntax=docker/dockerfile:1
# ReleaseGate MCP server, streamable HTTP at /mcp. Build from the repository root:
#
#   docker build -f apps/mcp/Dockerfile -t releasegate-mcp .
#
# The image installs the MCP package and the workspace packages its tools call, the
# same set Render installs with `uv sync --package releasegate-mcp`, and runs as an
# unprivileged user on RG_MCP_PORT (8001). It binds 0.0.0.0, so the server refuses to
# start until RG_MCP_TOKEN is set: every request but /healthz must carry that token.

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
    uv sync --frozen --no-dev --no-install-workspace --package releasegate-mcp
# Every package, not only today's dependencies of the server, so a new workspace
# dependency needs no change here. Workspace packages are installed editable: the
# document AI package reads its prompts relative to its source folder.
COPY packages ./packages
COPY apps/mcp ./apps/mcp
COPY apps/worker ./apps/worker
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package releasegate-mcp \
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
        --home-dir /home/releasegate --shell /usr/sbin/nologin releasegate
WORKDIR /app
# Root owns the code; the service user can read it but not change it.
COPY --from=build /app /app
# The release policies the tools apply, and the project folders the graph tools read
# when no Neo4j is configured.
COPY policies ./policies
COPY data/synthetic ./data/synthetic
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    RG_MCP_HOST=0.0.0.0 \
    RG_MCP_PORT=8001 \
    RG_POLICIES_DIR=/app/policies \
    RG_CORPUS_DIR=/app/data/synthetic
USER 10001:10001
EXPOSE 8001
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=5 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('RG_MCP_PORT', '8001')}/healthz\", timeout=4)"]
CMD ["python", "-m", "releasegate_mcp", "--transport", "http"]
