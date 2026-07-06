# Game API – SSOT (endpoints)

- `GET /api/game/me?player_id=<id>` – **Web UI bootstrap** (tick, has_village, workdir, reports_count, last_rejected)
- `GET /api/game/profile?player_id=<id>` – **Mini‑app profile** (coords and village info; returns `200` with `registered=false` when not registered)
- `GET /api/game/doctor?player_id=<id>` – **Legacy alias** of `/api/game/me` (**deprecated**; response includes `deprecated:true` + `use:"/api/game/me"`)

Notes:
- Web UI must call `/api/game/me`.
- Telegram mini‑app must call `/api/game/profile`.

## Open Beta Telegram bootstrap

`POST /api/telegram/bootstrap`

Purpose: when the Mini App opens inside Telegram, the player must exist.

Input:
- header `X-TG-InitData` (Telegram WebApp initData)

Behavior:
- validates initData using `TELEGRAM_BOT_TOKEN`
- derives `player_id = tg_<telegram_user_id>`
- if player already has a village: returns `ok:true` and `session_token`
- else queues `REGISTER` deterministically and returns `note` that the ticker will apply it soon