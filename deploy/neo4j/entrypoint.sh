#!/bin/bash
set -euo pipefail

if [[ -z "${NEO4J_PASSWORD:-}" ]]; then
  echo "NEO4J_PASSWORD is not set; refusing to start without authentication" >&2
  exit 64
fi
export NEO4J_AUTH="neo4j/${NEO4J_PASSWORD}"
unset NEO4J_PASSWORD

exec /startup/docker-entrypoint.sh "$@"
