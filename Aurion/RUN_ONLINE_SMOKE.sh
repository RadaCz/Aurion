#!/usr/bin/env bash
set -euo pipefail
# Single-domain online smoke (Online Baseline, BLOK E).
# Walks one public base URL: / /game /api /studio /status /proofs + ops auth.
# Defaults to the local dry-run proxy. Examples:
#   ./RUN_ONLINE_SMOKE.sh
#   ./RUN_ONLINE_SMOKE.sh https://your-domain
BASE="${1:-http://127.0.0.1:8088}"
exec python -m tools.aurion_online_smoke_v2 --base "$BASE"
