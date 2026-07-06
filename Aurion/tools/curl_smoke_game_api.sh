#!/usr/bin/env bash
set -euo pipefail

# Aurion Game API curl smoke
#
# Usage:
#   tools/curl_smoke_game_api.sh [base_url] [player_id]
#
# Example (default port from RUN.cmd is 8098):
#   tools/curl_smoke_game_api.sh http://127.0.0.1:8098 alice

BASE_URL="${1:-http://127.0.0.1:8098}"
PLAYER_ID="${2:-alice}"

echo "[CURL_SMOKE] base_url=${BASE_URL} player_id=${PLAYER_ID}"

fail() {
  echo "[CURL_SMOKE] FAIL: $*" >&2
  exit 2
}

need_ok() {
  local name="$1"
  local url="$2"
  local out
  echo "[CURL_SMOKE] GET ${name}: ${url}"
  out="$(curl -fsS "${url}")" || fail "curl failed: ${name}"
  echo "${out}"
  echo "${out}" | grep -q '"status"\s*:\s*"ok"' || fail "missing status=ok: ${name}"
}

echo "[CURL_SMOKE] Note: Full E2E command + tick flow is implemented in tools/smoke_game_e2e.ps1 (Windows PowerShell)."

# 1) Basic health.
need_ok "health" "${BASE_URL}/api/health"

# 2) Game health (read-only).
need_ok "game_health" "${BASE_URL}/api/game/health"

echo "[CURL_SMOKE] OK"
