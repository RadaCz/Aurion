#!/usr/bin/env bash
set -euo pipefail
python -m tools.ui_scene_director_gate_v1 --report-dir reports/ui_scene_director "$@"
