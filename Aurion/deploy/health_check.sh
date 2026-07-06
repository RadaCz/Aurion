#!/usr/bin/env bash
# =============================================================
# deploy/health_check.sh
# Lightweight monitoring health check for Aurion on VPS.
#
# Usage:
#   bash health_check.sh [--json] [--alert-email user@example.com]
#
# Exit codes:
#   0 — all green
#   1 — one or more checks failed
#
# Add to cron for monitoring (every 5 minutes):
#   */5 * * * * /opt/aurion/app/deploy/health_check.sh --alert-email you@example.com >> /var/lib/aurion/logs/health.log 2>&1
# =============================================================
set -uo pipefail

GAME_URL="${AURION_GAME_URL:-http://127.0.0.1:8098/}"
STUDIO_URL="${AURION_STUDIO_URL:-http://127.0.0.1:8080/}"
DATA_DIR="${DATA_DIR:-/var/lib/aurion}"
DISK_WARN_PCT=85   # warn when disk > 85%
MEM_WARN_MB=200    # warn when free RAM < 200 MB
JSON_OUT=0
ALERT_EMAIL=""

# Parse args
while [[ $# -gt 0 ]]; do
  case "$1" in
    --json)         JSON_OUT=1; shift ;;
    --alert-email)  ALERT_EMAIL="$2"; shift 2 ;;
    *) shift ;;
  esac
done

ts() { date '+%Y-%m-%dT%H:%M:%S'; }
TIMESTAMP=$(ts)
OVERALL="ok"
declare -A RESULTS

# ---- HTTP check ----
http_check() {
  local label="$1" url="$2"
  local code
  code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 "$url" 2>/dev/null || echo "000")
  if [[ "$code" -ge 200 && "$code" -lt 500 ]]; then
    RESULTS[$label]="ok:$code"
  else
    RESULTS[$label]="fail:$code"
    OVERALL="fail"
  fi
}

# ---- Service check ----
service_check() {
  local label="$1" svc="$2"
  if systemctl is-active --quiet "$svc" 2>/dev/null; then
    RESULTS[$label]="ok:active"
  else
    RESULTS[$label]="fail:inactive"
    OVERALL="fail"
  fi
}

# ---- Disk check ----
disk_check() {
  local use_pct
  use_pct=$(df -h / | awk 'NR==2{print $5}' | tr -d '%')
  if [[ "${use_pct:-0}" -lt "$DISK_WARN_PCT" ]]; then
    RESULTS["disk"]="ok:${use_pct}%"
  else
    RESULTS["disk"]="warn:${use_pct}%"
    # Don't fail on disk warnings, just flag
  fi
}

# ---- Memory check ----
mem_check() {
  local free_mb
  free_mb=$(free -m | awk 'NR==2{print $7}')
  if [[ "${free_mb:-0}" -gt "$MEM_WARN_MB" ]]; then
    RESULTS["memory"]="ok:${free_mb}MB_free"
  else
    RESULTS["memory"]="warn:${free_mb}MB_free"
  fi
}

# ---- Log size check ----
log_check() {
  local game_log="$DATA_DIR/logs/game.log"
  local size_mb=0
  if [[ -f "$game_log" ]]; then
    size_mb=$(du -sm "$game_log" 2>/dev/null | cut -f1 || echo 0)
  fi
  RESULTS["log_size"]="ok:${size_mb}MB"
  if [[ "$size_mb" -gt 500 ]]; then
    RESULTS["log_size"]="warn:${size_mb}MB_large"
  fi
}

# ================================================================
# Run all checks
# ================================================================
http_check    "game_api"    "$GAME_URL"
http_check    "studio_api"  "$STUDIO_URL"
service_check "svc_game"    "aurion-game"
service_check "svc_studio"  "aurion-studio"
disk_check
mem_check
log_check

# ================================================================
# Output
# ================================================================
if [[ "$JSON_OUT" -eq 1 ]]; then
  python3 - << PYEOF
import json
results = $(python3 -c "
d = {}
$(for k in "${!RESULTS[@]}"; do echo "d['$k'] = '${RESULTS[$k]}'"; done)
import json; print(json.dumps(d))
")
print(json.dumps({
    'timestamp': '$TIMESTAMP',
    'overall': '$OVERALL',
    'checks': results,
}, indent=2))
PYEOF
else
  echo "[$TIMESTAMP] AURION HEALTH — $OVERALL"
  for k in "${!RESULTS[@]}"; do
    v="${RESULTS[$k]}"
    if [[ "$v" == ok* ]]; then
      echo "  ✓ $k: $v"
    elif [[ "$v" == warn* ]]; then
      echo "  ⚠ $k: $v"
    else
      echo "  ✗ $k: $v"
    fi
  done
fi

# ================================================================
# Alert email on failure
# ================================================================
if [[ "$OVERALL" == "fail" && -n "$ALERT_EMAIL" ]]; then
  FAILED_LIST=$(for k in "${!RESULTS[@]}"; do
    [[ "${RESULTS[$k]}" == fail* ]] && echo "  $k: ${RESULTS[$k]}"
  done)
  echo -e "Subject: [Aurion] Health check FAILED @ $TIMESTAMP\n\nFailed checks:\n$FAILED_LIST\n\nRun: journalctl -u aurion-game -n 50" \
    | sendmail "$ALERT_EMAIL" 2>/dev/null || true
fi

[[ "$OVERALL" == "ok" ]] && exit 0 || exit 1
