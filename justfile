# ReleaseGate developer commands. Run `just --list` to see them all.

set dotenv-load := false

# Lint and check formatting
lint:
    uv run ruff check .
    uv run ruff format --check .

# Format the code
fmt:
    uv run ruff format .
    uv run ruff check --fix .

# Run hygiene hooks: whitespace, large files, YAML/TOML, private keys, gitleaks
hygiene:
    uv run pre-commit run --all-files

# Type-check the Python workspace
typecheck:
    uv run pyright

# Run unit and property tests
test *args:
    uv run pytest {{args}}

# Regenerate the committed JSON Schemas of the public contract
schemas:
    uv run python -m releasegate_core.schema_export

# Apply database migrations (RG_DATABASE_URL)
migrate *args='upgrade':
    uv run python -m releasegate_core.db.migrate {{args}}

# Start Postgres, Redis, MinIO and Neo4j and wait until they are healthy
infra-up:
    docker compose -f deploy/docker-compose.yml up -d --wait postgres redis minio neo4j

# Stop the infrastructure services (data volumes are kept)
infra-down:
    docker compose -f deploy/docker-compose.yml down

# Run the tests against the Compose infrastructure
test-infra *args:
    RG_TEST_DATABASE_URL=postgresql+psycopg://releasegate:releasegate@localhost:55432/releasegate \
    RG_TEST_S3_ENDPOINT=http://localhost:59000 \
    RG_TEST_NEO4J_URI=bolt://localhost:57687 \
    uv run pytest {{args}}

# Project the synthetic documents into the evidence graph (RG_NEO4J_*)
graph-sync *args:
    uv run python -m releasegate_graph sync data/synthetic {{args}}

# Rebuild the web app's graph snapshot from the synthetic documents
graph-export:
    uv run python -m releasegate_graph export data/synthetic --out-dir apps/web/public/graph

# Judge demo: switchgear SWGR-A through the MCP server, approved, changed and unreviewed
demo:
    uv run python scripts/demo_switchgear.py

# Assess a package folder without starting the server
[positional-arguments]
check *args:
    uv run releasegate check "$@"

# Rebuild the Alpha snapshot and page renders (override with as_of=YYYY-MM-DD)
engine-export as_of='2026-12-07':
    #!/usr/bin/env bash
    set -euo pipefail
    staging="$(mktemp -d)"
    trap 'rm -rf "$staging"' EXIT
    uv run python -m releasegate_worker web-export data/synthetic/ALPHA \
        --as-of {{quote(trim_start_match(as_of, "as_of=") + "T09:00:00+05:30")}} \
        --out "$staging/alpha.json" --image-dir "$staging/evidence"
    rm -f apps/web/public/evidence/*.png
    find "$staging/evidence" -name '*.png' -exec mv {} apps/web/public/evidence/ \;
    mv "$staging/alpha.json" "$staging/alpha-documents.json" apps/web/src/preview/engine/

# Rebuild every web snapshot from a fresh engine run
web-snapshots: engine-export drafts-export calendar-export views-export lead-times-export

# Rebuild the web app's lead-time ranges from the quotes of every synthetic project
lead-times-export as_of='2026-12-07':
    uv run python -m releasegate_worker lead-times data/synthetic \
        --as-of {{quote(trim_start_match(as_of, "as_of=") + "T09:00:00+05:30")}} \
        --target ALPHA/SWGR-A --out apps/web/src/preview/lead-times.json

# Rebuild the web app's draft snapshot: preview envelopes through draft_actions
drafts-export:
    #!/usr/bin/env bash
    set -euo pipefail
    envelopes="$(mktemp)"
    trap 'rm -f "$envelopes"' EXIT
    node apps/web/scripts/export-preview-envelopes.mjs > "$envelopes"
    uv run python -m releasegate_actions "$envelopes" --out apps/web/src/preview/drafts.json

# Rebuild the web app's release calendar: preview envelopes into the agenda and the .ics feed
calendar-export:
    #!/usr/bin/env bash
    set -euo pipefail
    envelopes="$(mktemp)"
    trap 'rm -f "$envelopes"' EXIT
    node apps/web/scripts/export-preview-envelopes.mjs > "$envelopes"
    uv run python -m releasegate_actions.calendar_export "$envelopes" \
        --json apps/web/src/preview/calendar.json --ics apps/web/public/calendar/alpha.ics

# Rebuild the web app's weekly brief and printable evidence packets from the preview envelopes
views-export:
    #!/usr/bin/env bash
    set -euo pipefail
    envelopes="$(mktemp)"
    trap 'rm -f "$envelopes"' EXIT
    node apps/web/scripts/export-preview-envelopes.mjs > "$envelopes"
    uv run python -m releasegate_actions.views_export "$envelopes" \
        --brief apps/web/src/preview/brief.json --evidence-dir apps/web/public/packets

# Build and start the whole stack: web on 3000, API on 8000, MCP on 8001, seeded on start
up:
    docker compose -f deploy/docker-compose.yml up --build

# Stop the whole stack (data volumes are kept)
down:
    docker compose -f deploy/docker-compose.yml down

# Build and start the stack with no route out: same ports, through one gateway
offline:
    docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.offline.yml up --build

# Start the air-gapped stack, prove no container can reach outside, and decide a synthetic package
offline-check *args:
    scripts/offline_check.sh {{args}}

# While online, download the local model (RG_MODEL_LOCAL) for the air-gapped stack
offline-model:
    docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.offline.yml --profile pull-model run --rm ollama-pull

# Stop the air-gapped stack (data volumes are kept)
offline-down:
    docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.offline.yml --profile local-model down
