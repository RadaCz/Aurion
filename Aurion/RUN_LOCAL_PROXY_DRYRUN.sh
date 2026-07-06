#!/usr/bin/env bash
set -euo pipefail
# Local single-domain dry run (Online Baseline, BLOK F).
# One public port in front of Game + Studio, applying the canonical Caddy
# routing (strip /game + /studio, keep /api). Start Game on 8098 and Studio on
# 8080 first, run this in one terminal, then: RUN_ONLINE_SMOKE.sh http://127.0.0.1:8088
PORT="${1:-8088}"
exec python -m tools.local_reverse_proxy_v1 --port "$PORT" --game 127.0.0.1:8098 --studio 127.0.0.1:8080
