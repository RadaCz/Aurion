#!/usr/bin/env bash
# NOTE: health checks below use the LEGACY dev ports 8098/8080. The canonical
# production ports are 18098/18080 (see deploy/linux/GO_LIVE_HTTPS.md). Adjust
# the health-check URLs if you run the canonical systemd units.
# =============================================================
# deploy/deploy_update.sh
# Zero-downtime code update for an already-setup Aurion VPS.
#
# Usage (run as root or aurion user with sudo):
#   bash deploy_update.sh [--branch main] [--skip-tests]
#
# What it does:
#   1) Git pull (or rsync from local path if $DEPLOY_SOURCE is set)
#   2) pip install -r requirements.txt (incremental, fast)
#   3) Regenerates TEST_MANIFEST.json
#   4) Runs T0 smoke tests (skip with --skip-tests)
#   5) Rolling restart: studio first, then game API
#   6) Health check with rollback on failure
#   7) Writes deploy log entry
# =============================================================
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/aurion/app}"
VENV_DIR="${APP_DIR}/../venv"
DATA_DIR="${DATA_DIR:-/var/lib/aurion}"
BRANCH="${DEPLOY_BRANCH:-main}"
SKIP_TESTS=0
DEPLOY_LOG="$DATA_DIR/logs/deploys.log"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
log()     { echo -e "${GREEN}[deploy]${NC} $*"; }
warn()    { echo -e "${YELLOW}[warn]  ${NC} $*"; }
fail()    { echo -e "${RED}[FAIL]  ${NC} $*"; exit 1; }
ts()      { date '+%Y-%m-%dT%H:%M:%S'; }
rollback(){ warn "Rolling back to previous commit..."; git -C "$APP_DIR" checkout HEAD~1 -- . 2>/dev/null || true; systemctl restart aurion-game aurion-studio; }

# ---- Parse args ----
while [[ $# -gt 0 ]]; do
  case "$1" in
    --branch)   BRANCH="$2"; shift 2 ;;
    --skip-tests) SKIP_TESTS=1; shift ;;
    *) warn "Unknown arg: $1"; shift ;;
  esac
done

# ---- Become aurion user if running as root ----
if [[ $EUID -eq 0 ]]; then
  warn "Running as root — delegating to aurion user..."
  sudo -u aurion APP_DIR="$APP_DIR" DATA_DIR="$DATA_DIR" \
    bash "$(realpath "${BASH_SOURCE[0]}")" "$@"
  exit $?
fi

log "=== Aurion Deploy Update @ $(ts) ==="
log "  App dir : $APP_DIR"
log "  Branch  : $BRANCH"
log "  Tests   : $([ $SKIP_TESTS -eq 1 ] && echo 'SKIPPED' || echo 'yes')"
echo

# ================================================================
# 1. Pull code
# ================================================================
log "[1/6] Pulling code..."
cd "$APP_DIR"

if [[ -n "${DEPLOY_SOURCE:-}" ]]; then
  log "  rsync from $DEPLOY_SOURCE..."
  rsync -a --delete \
    --exclude='.git' --exclude='__pycache__' --exclude='*.pyc' \
    --exclude='.venv' --exclude='_aurion_work_root*' --exclude='.env' \
    "$DEPLOY_SOURCE/" "$APP_DIR/"
else
  if git -C "$APP_DIR" rev-parse --is-inside-work-tree &>/dev/null; then
    BEFORE_SHA=$(git rev-parse HEAD)
    git fetch origin --quiet
    git checkout "$BRANCH" --quiet
    git pull origin "$BRANCH" --quiet
    AFTER_SHA=$(git rev-parse HEAD)
    if [[ "$BEFORE_SHA" == "$AFTER_SHA" ]]; then
      log "  Already at latest ($AFTER_SHA). Nothing to do."
      exit 0
    fi
    log "  Updated: ${BEFORE_SHA:0:8} → ${AFTER_SHA:0:8}"
  else
    warn "  Not a git repo and DEPLOY_SOURCE not set — using existing code."
  fi
fi

# ================================================================
# 2. Pip install
# ================================================================
log "[2/6] Installing Python dependencies..."
"$VENV_DIR/bin/pip" install -r "$APP_DIR/requirements.txt" \
  --quiet --upgrade-strategy only-if-needed 2>&1 | tail -3 || \
  warn "pip install had warnings — continuing."
log "  Dependencies up-to-date."

# ================================================================
# 3. Regenerate manifests
# ================================================================
log "[3/6] Regenerating TEST_MANIFEST.json..."
cd "$APP_DIR"
"$VENV_DIR/bin/python" tools/tests_manifest.py 2>/dev/null && \
  log "  TEST_MANIFEST.json updated." || \
  warn "  tests_manifest.py failed — continuing."

# ================================================================
# 4. Smoke tests (T0)
# ================================================================
if [[ $SKIP_TESTS -eq 0 ]]; then
  log "[4/6] Running T0 smoke tests..."
  "$VENV_DIR/bin/python" -m pytest tests/ -m "smoke or t0" -q \
    --tb=short --no-header 2>&1 | tail -10
  if [[ ${PIPESTATUS[0]} -ne 0 ]]; then
    fail "Smoke tests FAILED — aborting deploy. Fix tests and retry."
  fi
  log "  Smoke tests passed."
else
  log "[4/6] Tests skipped (--skip-tests)."
fi

# ================================================================
# 5. Rolling restart
# ================================================================
log "[5/6] Rolling restart..."
systemctl restart aurion-studio
sleep 2
systemctl restart aurion-game
sleep 3
log "  Services restarted."

# ================================================================
# 6. Health check
# ================================================================
log "[6/6] Health check..."
"$VENV_DIR/bin/python" - << 'PYEOF'
import urllib.request, sys, time

def check(label, url, retries=8):
    for i in range(retries):
        try:
            r = urllib.request.urlopen(url, timeout=3)
            print(f"  [OK ] {label}: HTTP {r.status}")
            return True
        except Exception as e:
            time.sleep(1.5)
    print(f"  [ERR] {label}: not responding")
    return False

ok  = check("Game API  ", "http://127.0.0.1:8098/")
ok &= check("Studio API", "http://127.0.0.1:8080/")
sys.exit(0 if ok else 1)
PYEOF

if [[ $? -ne 0 ]]; then
  warn "Health check failed — initiating rollback..."
  rollback
  fail "Deploy rolled back. Check logs: journalctl -u aurion-game -n 50"
fi

# ================================================================
# Deploy log
# ================================================================
SHA=$(git -C "$APP_DIR" rev-parse --short HEAD 2>/dev/null || echo "unknown")
mkdir -p "$(dirname "$DEPLOY_LOG")"
echo "$(ts)  sha=$SHA  branch=$BRANCH  tests=$([[ $SKIP_TESTS -eq 1 ]] && echo skipped || echo passed)" \
  >> "$DEPLOY_LOG"

echo
log "================================================================"
log "  DEPLOY COMPLETE @ $(ts)"
log "  Commit   : $SHA"
log "  Game API : http://127.0.0.1:8098/"
log "  Studio   : http://127.0.0.1:8080/"
log "  Deploy log: $DEPLOY_LOG"
log "================================================================"
