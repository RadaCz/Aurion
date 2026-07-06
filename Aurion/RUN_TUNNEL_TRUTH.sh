#!/usr/bin/env bash
set -euo pipefail
# One-button PUBLIC HTTPS proof via a tunnel (ngrok / cloudflared) — no VPS.
#   1) in another terminal:  ngrok http 8088
#   2) ./RUN_TUNNEL_TRUTH.sh https://<sub>.ngrok-free.dev          (smoke + exit)
#      ./RUN_TUNNEL_TRUTH.sh https://<sub>.ngrok-free.dev hold     (smoke + keep serving)
# Boots Game + Studio + reverse proxy on 127.0.0.1:8088 in PUBLIC MODE and runs
# smoke_v2 against the public URL. Writes reports/aurion_online_smoke_tunnel.json.
if [[ $# -lt 1 ]]; then
  echo "Usage: ./RUN_TUNNEL_TRUTH.sh <public-base-url> [hold]"
  exit 2
fi
HOLD=""
if [[ "${2:-}" == "hold" ]]; then HOLD="--hold"; fi
exec python -m tools.serve_and_smoke_v1 --serve-port 8088 --base "$1" ${HOLD}
