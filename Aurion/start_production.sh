#!/usr/bin/env bash
# ============================================================
# Aurion — Production start script (Linux/VPS)
# Usage: bash start_production.sh
# Reads environment from .env file in same directory.
# ============================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Load .env if present
if [ -f ".env" ]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
    echo "[aurion] Loaded .env"
fi

# Defaults
AURION_MODE="${AURION_MODE:-open_beta}"
AURION_DATA_DIR="${AURION_DATA_DIR:-/var/aurion/data}"
AURION_STUDIO_DATA_DIR="${AURION_STUDIO_DATA_DIR:-/var/aurion/studio_data}"
AURION_GAME_HOST="${AURION_GAME_HOST:-0.0.0.0}"
AURION_GAME_PORT="${AURION_GAME_PORT:-8098}"
AURION_STUDIO_HOST="${AURION_STUDIO_HOST:-0.0.0.0}"
AURION_STUDIO_PORT="${AURION_STUDIO_PORT:-8099}"

mkdir -p "$AURION_DATA_DIR" "$AURION_STUDIO_DATA_DIR"

export AURION_MODE AURION_DATA_DIR AURION_STUDIO_DATA_DIR
export AURION_GAME_HOST AURION_GAME_PORT
export AURION_STUDIO_HOST AURION_STUDIO_PORT

echo "[aurion] Starting Game API on $AURION_GAME_HOST:$AURION_GAME_PORT ..."
python -m clients.game_api \
    --host "$AURION_GAME_HOST" \
    --port "$AURION_GAME_PORT" \
    --work-root "$AURION_DATA_DIR" \
    &
GAME_PID=$!

echo "[aurion] Starting Studio API on $AURION_STUDIO_HOST:$AURION_STUDIO_PORT ..."
python -m studio.http_api_cli \
    --host "$AURION_STUDIO_HOST" \
    --port "$AURION_STUDIO_PORT" \
    --work-root "$AURION_STUDIO_DATA_DIR" \
    &
STUDIO_PID=$!

echo "[aurion] Game PID=$GAME_PID  Studio PID=$STUDIO_PID"
echo "[aurion] Both servers running. Press Ctrl+C to stop."

trap "echo '[aurion] Shutting down...'; kill $GAME_PID $STUDIO_PID 2>/dev/null; exit 0" INT TERM

wait $GAME_PID $STUDIO_PID
