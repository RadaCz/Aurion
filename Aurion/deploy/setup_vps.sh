#!/usr/bin/env bash
# !!! LEGACY (nginx + dev ports 8098/8080, /api/game routing) !!!
# This does NOT match the canonical single-domain model and will NOT pass
# tools/aurion_online_ready_gate_v2 (Caddy, ports 18098/18080, /game /studio /api).
# For the canonical public-HTTPS go-live, follow deploy/linux/GO_LIVE_HTTPS.md.
# =============================================================
# deploy/setup_vps.sh
# Full automated first-time VPS setup for Aurion on Ubuntu 22.04+
#
# Usage (as root or sudo user):
#   bash setup_vps.sh [YOUR_DOMAIN]
#
# Example:
#   bash setup_vps.sh play.aurion.game
#
# What this does:
#   1) System update + essential packages
#   2) Creates 'aurion' system user
#   3) Directory structure (/opt/aurion, /var/lib/aurion)
#   4) Python venv + pip install
#   5) Systemd services (game API + studio)
#   6) nginx reverse-proxy config
#   7) UFW firewall rules
#   8) Certbot SSL (if domain provided)
#   9) Final health check
# =============================================================
set -euo pipefail

DOMAIN="${1:-}"
APP_DIR="/opt/aurion/app"
DATA_DIR="/var/lib/aurion"
VENV_DIR="/opt/aurion/venv"
SERVICE_USER="aurion"
GAME_PORT="8098"
STUDIO_PORT="8080"
WEB_PORT="7070"
NGINX_CONF="/etc/nginx/sites-available/aurion"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
log()  { echo -e "${GREEN}[setup]${NC} $*"; }
warn() { echo -e "${YELLOW}[warn] ${NC} $*"; }
fail() { echo -e "${RED}[FAIL] ${NC} $*"; exit 1; }

# ---- Must be root or sudo ----
if [[ $EUID -ne 0 ]]; then
  fail "Run as root: sudo bash setup_vps.sh [domain]"
fi

log "=== AURION VPS Setup ==="
log "App:    $APP_DIR"
log "Data:   $DATA_DIR"
log "Domain: ${DOMAIN:-<none — SSL skipped>}"
echo

# ================================================================
# 1. System packages
# ================================================================
log "[1/9] Updating system and installing packages..."
apt-get update -qq
apt-get install -y -qq \
  python3.11 python3.11-venv python3.11-dev \
  python3-pip \
  nginx certbot python3-certbot-nginx \
  git curl wget \
  ufw fail2ban \
  htop jq \
  2>&1 | grep -E "^(Get:|Inst|Err)" || true

# Make python3 → python3.11
update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 1 2>/dev/null || true
log "Packages OK."

# ================================================================
# 2. Create aurion user
# ================================================================
log "[2/9] Creating system user '$SERVICE_USER'..."
if id "$SERVICE_USER" &>/dev/null; then
  log "  User '$SERVICE_USER' already exists."
else
  useradd --system --create-home --shell /bin/bash "$SERVICE_USER"
  log "  User '$SERVICE_USER' created."
fi

# ================================================================
# 3. Directory structure
# ================================================================
log "[3/9] Creating directories..."
mkdir -p "$APP_DIR" "$DATA_DIR/work" "$DATA_DIR/studio_data" "$DATA_DIR/logs" \
         "/opt/aurion/backups"
chown -R "$SERVICE_USER:$SERVICE_USER" "/opt/aurion" "$DATA_DIR"
chmod 750 "$DATA_DIR"
log "  Directories ready."

# ================================================================
# 4. Copy / sync application code
# ================================================================
log "[4/9] Syncing application code to $APP_DIR..."
# If running from within the repo, rsync it. Otherwise expect code already there.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

if [[ -f "$REPO_ROOT/clients/game_api/service.py" ]]; then
  log "  Syncing from $REPO_ROOT..."
  rsync -a --delete \
    --exclude='.git' --exclude='__pycache__' --exclude='*.pyc' \
    --exclude='.venv' --exclude='_aurion_work_root*' \
    --exclude='_tmp*' --exclude='*.log' --exclude='.env' \
    "$REPO_ROOT/" "$APP_DIR/"
  chown -R "$SERVICE_USER:$SERVICE_USER" "$APP_DIR"
  log "  Code synced."
else
  warn "  Repo not found at $REPO_ROOT — code must already be in $APP_DIR"
  [[ -f "$APP_DIR/clients/game_api/service.py" ]] || \
    fail "  No application code found. Copy repo to $APP_DIR first."
fi

# ================================================================
# 5. Python venv + pip
# ================================================================
log "[5/9] Setting up Python virtualenv..."
if [[ ! -f "$VENV_DIR/bin/python" ]]; then
  python3.11 -m venv "$VENV_DIR"
  log "  Virtualenv created at $VENV_DIR"
else
  log "  Virtualenv already exists — upgrading."
fi

"$VENV_DIR/bin/pip" install --upgrade pip --quiet

if [[ -f "$APP_DIR/requirements.txt" ]]; then
  "$VENV_DIR/bin/pip" install -r "$APP_DIR/requirements.txt" --quiet
  log "  requirements.txt installed."
else
  warn "  requirements.txt not found."
fi

chown -R "$SERVICE_USER:$SERVICE_USER" "$VENV_DIR"

# ================================================================
# 6. Environment file
# ================================================================
log "[6/9] Writing environment file..."
ENV_FILE="$APP_DIR/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  cat > "$ENV_FILE" << 'ENVEOF'
# Aurion Production Environment
# EDIT ALL VALUES BEFORE GOING LIVE.
AURION_PUBLIC_MODE=1
AURION_OPS_API_KEY=CHANGE_ME_LONG_RANDOM_STRING

# Stripe (get from dashboard.stripe.com)
STRIPE_SECRET_KEY=sk_live_REPLACE_ME
STRIPE_WEBHOOK_SECRET=whsec_REPLACE_ME

# Game API
AURION_WORKDIR=/var/lib/aurion/work
AURION_STUDIO_DATA=/var/lib/aurion/studio_data
AURION_HOST=127.0.0.1
AURION_PORT=8098

# Studio
STUDIO_HOST=127.0.0.1
STUDIO_PORT=8080

# Debug (set to 0 in production)
AURION_DEBUG=0
ENVEOF
  chown "$SERVICE_USER:$SERVICE_USER" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  warn "  Created $ENV_FILE — FILL IN REAL KEYS before starting services!"
else
  log "  $ENV_FILE already exists — leaving unchanged."
fi

# ================================================================
# 7. Systemd services
# ================================================================
log "[7/9] Installing systemd services..."

# Game API service
cat > /etc/systemd/system/aurion-game.service << SVCEOF
[Unit]
Description=Aurion Game API (port $GAME_PORT)
After=network.target
Wants=network.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$VENV_DIR/bin/python -m clients.game_api.service \\
    --workdir /var/lib/aurion/work \\
    --host 127.0.0.1 \\
    --port $GAME_PORT
Restart=on-failure
RestartSec=5
StandardOutput=append:$DATA_DIR/logs/game.log
StandardError=append:$DATA_DIR/logs/game.err.log
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
SVCEOF

# Studio service
cat > /etc/systemd/system/aurion-studio.service << SVCEOF
[Unit]
Description=Aurion Studio API (port $STUDIO_PORT)
After=network.target
Wants=network.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$VENV_DIR/bin/python -m studio.http_api_cli \\
    /var/lib/aurion/studio_data \\
    --host 127.0.0.1 \\
    --port $STUDIO_PORT
Restart=on-failure
RestartSec=5
StandardOutput=append:$DATA_DIR/logs/studio.log
StandardError=append:$DATA_DIR/logs/studio.err.log
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
SVCEOF

systemctl daemon-reload
systemctl enable aurion-game aurion-studio
log "  Services installed and enabled."

# ================================================================
# 8. nginx config
# ================================================================
log "[8/9] Configuring nginx..."

NGINX_DOMAIN="${DOMAIN:-_}"

cat > "$NGINX_CONF" << NGINXEOF
# Aurion nginx config — generated by setup_vps.sh
# Edit and run 'nginx -t && systemctl reload nginx' to apply changes.

map \$http_upgrade \$connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 80;
    server_name $NGINX_DOMAIN;

    # Security headers
    add_header X-Frame-Options        DENY;
    add_header X-Content-Type-Options nosniff;
    add_header X-XSS-Protection       "1; mode=block";

    # Static game web files
    location / {
        root $APP_DIR/aurion_web;
        index index.html;
        try_files \$uri \$uri/ =404;
        expires 5m;
        access_log off;
    }

    # Game API
    location /api/game/ {
        proxy_pass         http://127.0.0.1:$GAME_PORT;
        proxy_set_header   Host            \$host;
        proxy_set_header   X-Real-IP       \$remote_addr;
        proxy_set_header   X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_read_timeout 30s;
        proxy_connect_timeout 5s;
    }

    # Studio API
    location /api/studio/ {
        proxy_pass         http://127.0.0.1:$STUDIO_PORT;
        proxy_set_header   Host            \$host;
        proxy_set_header   X-Real-IP       \$remote_addr;
        proxy_read_timeout 30s;
    }

    # Stripe webhook (bypasses CSRF, direct to studio)
    location /webhooks/stripe {
        proxy_pass http://127.0.0.1:$STUDIO_PORT;
        proxy_set_header Host \$host;
    }

    # Health endpoint
    location /health {
        proxy_pass http://127.0.0.1:$GAME_PORT/api/game/health;
    }

    access_log /var/log/nginx/aurion_access.log;
    error_log  /var/log/nginx/aurion_error.log;
}
NGINXEOF

ln -sf "$NGINX_CONF" /etc/nginx/sites-enabled/aurion 2>/dev/null || true
rm -f /etc/nginx/sites-enabled/default 2>/dev/null || true

nginx -t && systemctl reload nginx
log "  nginx configured and reloaded."

# ================================================================
# 9. Firewall
# ================================================================
log "[9/9 extra] Configuring UFW firewall..."
ufw allow OpenSSH   >/dev/null 2>&1 || true
ufw allow 'Nginx Full' >/dev/null 2>&1 || true
ufw --force enable  >/dev/null 2>&1 || true
log "  UFW: SSH + HTTP/HTTPS allowed."

# ================================================================
# Optional: Certbot SSL
# ================================================================
if [[ -n "$DOMAIN" && "$DOMAIN" != "_" ]]; then
  log "[SSL] Requesting Let's Encrypt cert for $DOMAIN..."
  certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos \
    --email "admin@$DOMAIN" --redirect \
    2>&1 | tail -5 || warn "Certbot failed — run manually: certbot --nginx -d $DOMAIN"
else
  warn "[SSL] No domain provided — skipping SSL. Run later:"
  warn "      certbot --nginx -d YOUR_DOMAIN --redirect"
fi

# ================================================================
# 10. Start services + final health check
# ================================================================
log "Starting services..."
systemctl start aurion-game aurion-studio || warn "Service start failed — check logs."
sleep 3

log "Health check..."
python3 - << 'PYEOF'
import urllib.request, sys, time

def check(label, url, retries=5):
    for i in range(retries):
        try:
            r = urllib.request.urlopen(url, timeout=3)
            print(f"  [OK ] {label}: {r.status}")
            return True
        except Exception:
            time.sleep(1)
    print(f"  [ERR] {label}: not responding — check logs.")
    return False

ok = True
ok &= check("Game API  (8098)", "http://127.0.0.1:8098/")
ok &= check("Studio API(8080)", "http://127.0.0.1:8080/")
sys.exit(0 if ok else 1)
PYEOF

echo
log "================================================================"
log "  SETUP COMPLETE"
log "  Game API  : http://${DOMAIN:-127.0.0.1}/"
log "  Status    : systemctl status aurion-game aurion-studio"
log "  Logs      : journalctl -u aurion-game -f"
log "  !!! Edit $ENV_FILE with real STRIPE_SECRET_KEY before live !!!"
log "================================================================"
