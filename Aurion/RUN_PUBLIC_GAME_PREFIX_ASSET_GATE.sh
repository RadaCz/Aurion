#!/usr/bin/env bash
set -euo pipefail
python -m tools.public_game_prefix_asset_gate_v1 --report-dir reports/public_game_prefix_assets "$@"
