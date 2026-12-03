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

# Start the whole stack locally
up:
    docker compose -f deploy/docker-compose.yml up --build
