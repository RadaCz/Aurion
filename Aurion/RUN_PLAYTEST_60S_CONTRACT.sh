#!/usr/bin/env bash
# Aurion — Game API playtest 60s contract
# Runs the full HTTP player loop (health, new player, profile, map, travel,
# dungeon_enter, export) against a fresh local ephemeral server.
# No Playwright. Pure HTTP.
#
# Usage:
#   ./RUN_PLAYTEST_60S_CONTRACT.sh
#   ./RUN_PLAYTEST_60S_CONTRACT.sh --reset-workdir
#   ./RUN_PLAYTEST_60S_CONTRACT.sh --base-url http://localhost:8080

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

python tools/game_api_playtest_60s_contract_v1.py "$@"
EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo "[PLAYTEST_60S] PASS"
else
    echo "[PLAYTEST_60S] FAIL - exit code $EXIT_CODE"
fi

exit $EXIT_CODE
