#!/command/with-contenv bashio
# shellcheck shell=bash

bashio::log.info "Starting Plants $(bashio::addon.version)"

export PLANTS_DATA_DIR=/data
PLANTS_VERSION="$(bashio::addon.version)"
export PLANTS_VERSION
# Only the Home Assistant Ingress proxy may talk to the app.
export PLANTS_INGRESS_ONLY=1

cd /app || bashio::exit.nok "App folder missing"
exec /opt/venv/bin/python -m uvicorn plants.main:app \
    --host 0.0.0.0 --port 8100 \
    --no-proxy-headers --no-server-header \
    --log-level warning
