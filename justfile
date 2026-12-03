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

# Type-check the Python workspace
typecheck:
    uv run pyright

# Run unit and property tests
test *args:
    uv run pytest {{args}}

# Start the whole stack locally
up:
    docker compose -f deploy/docker-compose.yml up --build
