# Aurion public deploy (Linux VPS)

This repo supports two frontends:
- Web UI (browser) served from the same host
- Telegram Mini App (web app opened inside Telegram)

## 0) Canonical topology (one truth)

Public sees ONE domain. Behind it, Game and Studio are separate services joined
by the reverse proxy (Caddy), never by imports.

| Surface | Public URL           | Backend                  |
|---------|----------------------|--------------------------|
| Portal  | `/`                  | static `aurion_web`      |
| Game UI | `/game`              | `127.0.0.1:18098` (strip)|
| Game API| `/api/*`             | `127.0.0.1:18098` (keep) |
| Studio  | `/studio`            | `127.0.0.1:18080` (strip)|
| Status  | `/status/*`          | static                   |
| Proofs  | `/proofs`            | static proof hub         |

Canonical production ports: **Game 18098, Studio 18080** (see
`deploy/linux/systemd/*` and `deploy/linux/Caddyfile`). Local dev uses
**Game 8098, Studio 8080**. `/game` and `/studio` are **prefix-stripped** by the
proxy because the services serve their UI at their own root; `/api/*` keeps its
prefix because the Game service routes on `/api/...`.

Canonical reverse proxy is **Caddy**. The `deploy/nginx.conf` + `docker-compose.yml`
pair is a self-consistent **alternative** (containers publish Game 8098 / Studio 8099).

## 1) Layout

Recommended:
- code: `/opt/aurion/app`
- persistent data: `/var/lib/aurion/game_work` (game), `/var/lib/aurion/studio_work` (studio)
- logs: `/var/log/aurion`

Never write runtime artifacts into the repo checkout.

## 2) Environment

Copy `deploy/.env.production` to `.env`, fill in secrets, `chmod 600 .env`.

Required for public internet — the **hardened posture is all four**; missing any one
leaves the admin / ops / debug / destructive surface open (verified in step 7):
- `AURION_PUBLIC_MODE=1`
- `AURION_DEV_MODE=0` (or unset) — blocks `/api/game/dev/*` incl. the destructive world-wipe
- `AURION_OPS_API_KEY=<long_random_string>` — gates `/api/ops/*`
- `AURION_ADMIN_TOKEN=<long_random_string>` — gates `/api/game/admin/*`
- `AURION_WORKDIR=/var/lib/aurion/game_work`

Canonical production ports:
- `AURION_PORT=18098`
- `STUDIO_PORT=18080`

## 3) Systemd services (canonical)

Use the units in `deploy/linux/systemd/`:

```bash
sudo cp deploy/linux/systemd/aurion-game.service   /etc/systemd/system/
sudo cp deploy/linux/systemd/aurion-studio.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now aurion-game.service aurion-studio.service
sudo systemctl status aurion-game.service aurion-studio.service
```

The other `deploy/*.service` / `deploy/linux/aurion*.service` files are LEGACY
variants kept for reference; the units above are the single source of truth.

## 4) HTTPS reverse proxy (Caddy)

Install caddy and copy `deploy/linux/Caddyfile` to `/etc/caddy/Caddyfile`
(set your real domain first), then:

```bash
sudo systemctl reload caddy
```

The proxy expects Game on `127.0.0.1:18098` and Studio on `127.0.0.1:18080`.

## 5) Smoke URLs

- Portal:     `https://<your-domain>/`
- Game UI:    `https://<your-domain>/game`
- Game health:`https://<your-domain>/api/health`
- Studio UI:  `https://<your-domain>/studio`
- Studio health: `https://<your-domain>/studio/health`
- Status:     `https://<your-domain>/status`
- Proofs:     `https://<your-domain>/proofs`

Run the single-domain smoke against the live URL:

```bash
python -m tools.aurion_online_smoke_v2 --base https://<your-domain>
```

For the Telegram Mini App, set `https://<your-domain>/game` in BotFather.

## 6) Verify the public surface is safe (RUN THIS — do not skip)

After the proxy is live, prove the hardened posture holds. The gate asserts public
routes are reachable and every debug/admin/ops/destructive route returns 401/403/404:

```bash
python -m tools.public_surface_exposure_gate_v1 --base https://<your-domain>
# expect: AURION_NO_DEBUG_EXPOSURE_PASS
```

If it FAILS, a secret is missing (see step 2) — fix `.env`, restart the services, re-run.
Then run the single-domain truth smoke:

```bash
python -m tools.aurion_online_smoke_v2 --base https://<your-domain>
# expect: AURION_ONLINE_TRUTH_PASS
```

## 7) Security notes

- The public surface is only safe with **all four** env vars from step 2 set. Both the
  ops key and the admin token follow an "open if unconfigured" rule, so a half-configured
  host leaks: `/api/ops/*` and `/api/game/admin/*` answer without auth when their secret
  is absent. The exposure gate (step 6) is the release-blocking check for this.
- Management / debug / destructive endpoints (`/api/game/dev/*`, `/api/game/admin/*`,
  `/api/ops/*`) must never be reachable unauthenticated from the internet.
- Secrets live in `.env` (chmod 600) / a secrets manager — never in the URL, a commit, or logs.
- Run the AI runner / ops drills serially and at low concurrency; no destructive fuzzing
  against the public URL. Default `ALLOW_DESTRUCTIVE=0`.
