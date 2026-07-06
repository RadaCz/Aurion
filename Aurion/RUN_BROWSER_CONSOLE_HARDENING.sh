#!/usr/bin/env bash
set -euo pipefail
python -m tools.browser_console_p1_hardening_v1 --report-dir reports/browser_console_p1_hardening "$@"
