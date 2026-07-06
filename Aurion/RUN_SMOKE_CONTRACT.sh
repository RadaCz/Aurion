#!/usr/bin/env bash
set -euo pipefail

# AURION 601 deterministic Game API smoke/curl contract.
# Starts an ephemeral local server unless --base-url is passed through to the Python tool.

python tools/game_api_curl_smoke_contract_v1.py --reset-workdir "$@"
echo "[RUN_SMOKE_CONTRACT] PASS"
