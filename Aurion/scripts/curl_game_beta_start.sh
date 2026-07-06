#!/usr/bin/env bash
set -euo pipefail
BASE="${1:-http://127.0.0.1:8098}"
NICK="${2:-Radek}"

curl -s -X POST "$BASE/api/game/beta/start" \
  -H "Content-Type: application/json" \
  --data "{\"desired_name\":\"$NICK\",\"do_register\":true,\"do_open_village\":true,\"immediate_apply\":true}" \
  | sed -e 's/\\r$//'
