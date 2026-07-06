#!/usr/bin/env bash
set -euo pipefail
# One-button local single-domain online truth (Online Baseline, BLOK 5/2).
# Boots Game + Studio + the reverse proxy in PUBLIC MODE and runs smoke_v2
# through one port. No VPS, no manual server starts. Writes:
#   reports/aurion_online_smoke_v2.json  -> AURION_ONLINE_TRUTH_PASS
#   reports/aurion_online_ready_v2.json   -> AURION_ONLINE_READY_V2
exec python -m tools.aurion_online_ready_gate_v2 --local-dryrun
