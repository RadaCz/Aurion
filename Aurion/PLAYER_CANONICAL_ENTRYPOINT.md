# Player canonical entrypoint (single source of truth)

_Resolves the split-brain: there were multiple game UIs and it was never stated which one a
player actually uses. This document decides it. (KNOWN_ISSUES.md P0.4.)_

## Decision

**Official player client = `aurion_web/play.html`** (the polished public game: resource HUD,
isometric village, build queue, map, scout/travel, NPC raid, onboarding coach, Reports feed).

Everything else is **legacy / dev / prototype** (see the table below). The golden-loop UI
contracts (`tests/test_play_html_command_contracts_v1.py`) and the gameflow feed all target
this client.

## How to run the canonical client CORRECTLY

`play.html` talks to the API **same-origin** (`fetch("/api/game/...")`). It MUST therefore be
served by a process that also serves `/api` on the same host:port. A bare static file server
(e.g. `python -m http.server --directory aurion_web`) serves the HTML but has **no `/api`**, so
the game does not work there — that is the split-brain trap.

**Local (one command, single-origin, with a live world ticker):**

```bash
python -m tools.serve_and_smoke_v1 --serve-port 8080 --base http://127.0.0.1:8080 --ticker --ticker-interval 3 --hold
# then open:  http://127.0.0.1:8080/play.html
```

This boots Game + Studio behind the reverse proxy and an in-process world ticker (so the world
actually advances while a browser player acts — KNOWN_ISSUES P0.6). It serves `aurion_web` at
`/` and the Game API at `/api` on the SAME origin, so `play.html` works.

**Production:** the canonical Caddy single-origin deploy (`deploy/linux/README_PUBLIC_DEPLOY.md`)
serves `aurion_web` at `/` and the Game API at `/api` — `https://<domain>/play.html` is the
player URL. Set the Telegram Mini App to `https://<domain>/play.html` in BotFather.

## Entry-point classification

| Entry point | Role | Notes |
|---|---|---|
| `aurion_web/play.html` (served single-origin) | **CANONICAL PLAYER** | the only client to point players at |
| `tools.serve_and_smoke_v1 --ticker --hold` | **CANONICAL LOCAL LAUNCHER** | serves play.html + /api + ticker, one origin |
| Caddy deploy (`deploy/linux/`) | **CANONICAL PUBLIC LAUNCHER** | `https://<domain>/play.html` |
| `clients/game_api/web_ui` (`/game/`) | legacy / dev dashboard | the old text UI; what `ui_runtime_flow_gate_v1` (legacy) still tests |
| `START_AAA_PORTAL.cmd` static `aurion_web` on :7070 | broken for play | serves play.html but has no `/api` on :7070 |
| `AURION_PLAY.cmd` | **CANONICAL LOCAL LAUNCHER (fixed v637)** | serves play.html + /api + ticker single-origin on :8080, opens `/play.html` |
| `RUN_PUBLIC_BETA.cmd` | **CANONICAL LAN/PUBLIC-BETA LAUNCHER (fixed v639)** | single-origin play.html + /api + ticker bound to `0.0.0.0`; prints `/play.html` + `/studio` URLs |
| `START_AAA_PORTAL.cmd` | legacy / static | serves `aurion_web` only (no `/api`) — NOT a player path |
| `tools/ui_runtime_flow_gate_v1.py` | legacy `/game` gate | tests the old web_ui; NOT the canonical player path |
| `tools/play_html_golden_loop_gate_v1.py` | **CANONICAL PLAYER GATE (v640)** | boots the real single-origin stack and drives build→train→scout→raid→reports on `/play.html` |
| `aurion_web/game/phaser_game.html` | prototype | battle/visual prototype, not a player path |
| `clients/telegram_mini_app/` | not wired public | needs a serve route + BotFather + HTTPS (P1.5) |

## Unification status (KNOWN_ISSUES P0.2/P0.3/P0.5 — all resolved)

1. ✅ DONE (v637): `AURION_PLAY.cmd` launches the canonical single-origin stack and opens `/play.html`.
2. ✅ DONE (v639): `RUN_PUBLIC_BETA.cmd` retargeted to the canonical single-origin launcher (play.html on
   `0.0.0.0`); `tools/serve_and_smoke_v1` gained `--bind`; `tools/aurion_online_smoke_v2` asserts
   `canonical_player_ui`. Guard: `tests/test_canonical_player_route_v1.py`.
3. ✅ DONE (v640): canonical player gate `tools/play_html_golden_loop_gate_v1.py` (+ CI
   `tests/test_play_html_golden_loop_v1.py`). `tools/ui_runtime_flow_gate_v1.py` is kept, explicitly, as
   the LEGACY `/game` web_ui gate (not the player path).
4. ✅ DONE (v652): real browser DOM-click gate `tools/play_html_browser_gate_v1.py` opens `/play.html` in
   Chromium (Playwright), clicks the server-driven action, and asserts the world advances + the feed
   populates in the DOM (`PLAY_HTML_BROWSER_LOOP_PASS`). CI wrapper
   `tests/test_play_html_browser_click_loop_v1.py` skips cleanly when no Chromium; the flow-driven API
   variant is `tools/play_html_golden_loop_gate_v2.py`.
5. ✅ DONE (v666): Open Alpha phases A→G automated complete (`OPEN_ALPHA_PHASES_AUTOMATED_COMPLETE`).
   Canonical verify: `AURION.cmd verify` (T0+T1) or `python -m tools.release_candidate_gate_v1`.
   Player launch: `AURION.cmd play`. Human playtest: `reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md`
   (v666 facilitator packet: `reports/playtests/HUMAN_PLAYTEST_5P_V666.md`).
