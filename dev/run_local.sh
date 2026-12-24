#!/usr/bin/env bash
# Run the app on this computer for development: http://localhost:8100
# Claude starts this in the background and stops it at the end of a session.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$here/.."
export PLANTS_DATA_DIR="${PLANTS_DATA_DIR:-$here/data}"
export PLANTS_VERSION="${PLANTS_VERSION:-dev}"
mkdir -p "$PLANTS_DATA_DIR"

# Pillow comes from Alpine in the image, so it's added here.
# dev/.env holds the Claude API key for local testing (from Phase 1). Git ignores it,
# and Claude never reads it: uv loads it straight into the app.
env_args=()
if [ -f "$here/.env" ]; then env_args=(--env-file "$here/.env"); fi

cd "$root"
exec uv run --no-project --python 3.14 "${env_args[@]}" \
    --with-requirements plants/app/requirements.txt --with Pillow \
    python -m uvicorn plants.main:app --app-dir plants/app \
    --host 127.0.0.1 --port "${PORT:-8100}" --reload
