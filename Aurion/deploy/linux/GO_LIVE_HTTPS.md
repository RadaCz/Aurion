# Go live over public HTTPS — canonical runbook

This is the path that makes `aurion_online_ready_gate_v2 --base https://<domain>`
pass. It uses the **canonical** topology (Caddy + systemd, Game `18098` / Studio
`18080`, single domain). The older `deploy/setup_vps.sh` / `deploy/deploy_update.sh`
use **nginx + dev ports 8098/8080** and will NOT pass the single-domain gate —
treat them as legacy.

## 0) Prove it locally over real TLS first (no VPS)

```bash
python -m tools.aurion_online_ready_gate_v2 --local-dryrun --https
# -> AURION_ONLINE_TRUTH_PASS  (base https://127.0.0.1:..)  /  AURION_ONLINE_READY_V2
```

This exercises the exact HTTPS code path the public run uses (TLS handshake,
`https://` URLs, ops auth) — only the public host + CA-signed cert differ.

## 1) Build the clean deploy tree locally and copy it up

```bash
python -m tools.clean_deploy_tree_contract_v1 --materialize ../dist/aurion_online_deploy_tree
# -> CLEAN_ONLINE_DEPLOY_TREE_PASS  (no pyc/cache/tmp/.env/_aurion_work_root)
rsync -a ../dist/aurion_online_deploy_tree/  aurion@<server>:/opt/aurion/app/
```

## 2) Server: runtime dirs (data is NEVER inside /opt/aurion/app)

```bash
sudo mkdir -p /var/lib/aurion/game_work /var/lib/aurion/studio_work /var/log/aurion
sudo chown -R aurion:aurion /var/lib/aurion /var/log/aurion
```

## 3) Server: secrets

```bash
cp /opt/aurion/app/deploy/.env.production /opt/aurion/app/.env
# edit: AURION_PUBLIC_MODE=1, AURION_OPS_API_KEY=<64 hex>, ports 18098/18080,
#       AURION_WORKDIR=/var/lib/aurion/game_work, AURION_STUDIO_DATA=/var/lib/aurion/studio_work
chmod 600 /opt/aurion/app/.env
```

## 4) Server: canonical systemd units (ports 18098 / 18080)

```bash
sudo cp /opt/aurion/app/deploy/linux/systemd/aurion-game.service   /etc/systemd/system/
sudo cp /opt/aurion/app/deploy/linux/systemd/aurion-studio.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now aurion-game aurion-studio
```

## 5) Server: Caddy (public gate, automatic HTTPS)

```bash
sudo cp /opt/aurion/app/deploy/linux/Caddyfile /etc/caddy/Caddyfile
sudo sed -i 's/your-domain.example/<your-domain>/' /etc/caddy/Caddyfile
sudo systemctl reload caddy     # Caddy obtains the Let's Encrypt cert automatically
```

Caddy strips `/game` + `/studio` and keeps `/api` (see the Caddyfile comments).

## 6) THE PUBLIC PROOF

```bash
python -m tools.aurion_online_ready_gate_v2 \
    --base https://<your-domain> --ops-key <AURION_OPS_API_KEY>
# target: AURION_ONLINE_READY_V2   (smoke_v2: / /game /api /studio /status /proofs + ops 403/200)
```

For a brand-new domain whose cert is still issuing, add `--insecure` to skip TLS
verification for that one run, then re-run without it once the cert is live.

## 7) After it passes

- restart persistence on the box: restart both services, re-run the gate.
- `python -m tools.online_backup_restore_smoke_v1` style backup of
  `/var/lib/aurion/{game_work,studio_work}`.
- first URL self-session in an anonymous browser.
