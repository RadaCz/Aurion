#!/usr/bin/env bash
# Aurion — Unified Product Journey Contract v1
#
# Orchestrates Game API + Studio as one vertical product journey.
# No Playwright. Pure HTTP. Two ephemeral local servers (port=0).
#
# Usage:
#   ./RUN_PRODUCT_JOURNEY_CONTRACT.sh
#   ./RUN_PRODUCT_JOURNEY_CONTRACT.sh --reset-workdirs
#   ./RUN_PRODUCT_JOURNEY_CONTRACT.sh --game-url http://localhost:8080 --studio-url http://localhost:8081

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

python tools/unified_product_journey_contract_v1.py --reset-workdirs "$@"
EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo "[JOURNEY] PASS"
else
    echo "[JOURNEY] FAIL - exit code $EXIT_CODE"
fi

exit $EXIT_CODE
