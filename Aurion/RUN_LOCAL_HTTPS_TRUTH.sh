#!/usr/bin/env bash
set -euo pipefail
# One-button local single-domain truth over REAL TLS (Online Baseline).
# Boots Game + Studio + reverse proxy wrapped in a self-signed cert, runs
# smoke_v2 over https:// — the exact HTTPS code path the public run uses.
# Requires openssl on PATH. Writes reports/aurion_online_smoke_v2.json (https base).
exec python -m tools.aurion_online_ready_gate_v2 --local-dryrun --https
