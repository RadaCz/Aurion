# Known issues

_Last reviewed: 2026-07-10 (v708)._

## 2026-07-10 review summary

- Full pytest suite: 3506 passed (2026-07-09). `GAME_LOOP_GATE_PASS` 9/9 (2026-07-10).
- Repo now lives on GitHub (`origin` = RadaCz/Aurion, branch `main`, git root = v36 folder); commits may wait locally until the owner pushes.
- The "~15 systems wired but no UI" gap below has narrowed: research, expedition, craft/workshop, scout, threat/defense and gear now have player-facing surfaces (see `DEV_MAP.md`). Still backend-only or partial: alliances, mafia, market depth, PvP matchmaking, hero depth.
- Still true: **never publicly deployed, zero external playtesters** — the packet is ready and this is the top open item.
- Entries below this line are the running historical log (older fixes stay for reference).

## Golden loop (player: build→train→scout→raid→report) — status
**Fixed + runtime-verified (2026-06-14):**
- `aurion_web/play.html` **scout** sent coords in the query; backend reads the BODY. Fixed →
  `apiPost("/api/game/quick/scout",{x,y})`. Backend `quick/scout` `except` was missing `TypeError`
  so a missing body coord (`int(None)`) returned **500** — now `(…, TypeError)` → **400 bad_coords**.
- play.html **travel** sent flat top-level `x/y`; canonical `TRAVEL_START` needs
  `payload.{to_x,to_y,mode}`. Fixed. Regression: `tests/test_play_html_command_contracts_v1.py`.
- play.html **NPC raid** wired: map side-panel "⚔️ Najeď" → `quick/raid` (not `quick/attack_npc`,
  whose strict `npc.tier` marker map villages lack). Onboarding ATTACK step auto-finds an occupied
  target and raids it.

**RESOLVED in v637 (scheduler):**
- ~~TRAIN completes but troops are never credited~~ **FIXED.** Root cause was the event loop
  (`tick_runner.py` ~13226) doing `break` on the first future event; the append-only log is in
  EMISSION order, not execute_tick order, so a DUE `TRAIN_COMPLETE` was **starved behind a
  farther-future event**. Now: future events are skipped (not break), due events past the gap are
  applied, and `cursors.applied_events_ahead` tracks them so each applies **exactly once**. In-order
  logs stay byte-identical (golden-safe — the key is only written when non-empty). Tests:
  `test_event_scheduler_no_starvation_v1.py`, `test_event_scheduler_applied_ahead_exactly_once_v1.py`.

**Silent command rejection — MITIGATED (2026-06-23):**
- A command can be accepted by the quick endpoint (`queued:true`) and then **rejected at tick time**
  (e.g. `food_deficit` when a player never built food production) via a `COMMAND_REJECTED` event, with
  **no player feedback**. Now `read_status_summary` surfaces the player's latest rejection as
  `status.last_rejected {command_type, reason, execute_tick, …}`, and play.html toasts a localized,
  actionable message + shows a persistent card in Reports (`food_deficit → "málo jídla — postav Farmu/Pole"`).
  Runtime-confirmed: a TRAIN rejected for `food_deficit` now surfaces instead of vanishing.

**Loop reporting — RESOLVED (v641):**
- **Train count (was P0.8)**: TRAIN is **all-or-nothing** in the engine (`tick_runner` rejects the whole
  command if unaffordable — it never partial-accepts), so "Trénuju 1/5" cannot occur. The accepted
  `last_action_report` carries `lifecycle:"accepted"` + `requested_count`; the **completion** feed
  (`status.player_feed` → `TRAIN_FINISHED`) carries the real `+N`. Open only if partial training is ever introduced.
- **last_action_report is by design the ACCEPTED stage (P0.7 resolved)**: completion/failure truth lives in
  `status.player_feed` (BUILD_FINISHED / TRAIN_FINISHED / SCOUT_RESULT / RAID_RESULT / COMMAND_REJECTED, each
  tagged `completed`/`failed`), in-progress lives in `status.queues`. The three lifecycle layers are
  intentional, not a gap. The unified feed is built by `game/mvp/player_feed_v1.build_player_feed`.
- ~~`/api/game/reports/recent` returns `[]` after actions~~ **MITIGATED**: every accepted quick action
  now writes a `last_action_report` (logic in `clients/game_api/last_action_report.py`, called from
  the quick/* success path) and play.html's Reports tab shows it (summary + next hint). Runtime-verified
  for build/train/scout. `reports/recent` is still battle-only; the per-action feed now comes from
  `last_action_report`. (TRAVEL_START already wrote one.)

## Resolved recently
- **`python -m tools.game_selfcheck` default CLI failed** (P0.1) — defaulted to `examples/game_workdir`
  (inside the repo root), and the engine refuses repo-root writes ("Refusing to write inside repo root").
  Fixed: default workdir is now `../_aurion_work_root/game_selfcheck` (outside the repo); a repo-root
  `--workdir` fails fast with a clear message unless `--allow-repo-workdir`. Test:
  `tests/test_game_selfcheck_default_cli_v1.py`.
- **World froze under load** (`command_in_past` race between the API writer and the in-process
  ticker) — fixed: `game/client_writer.write_command` now stamps + appends under the same
  `get_workdir_lock` the ticker holds. Builds/trains/raids complete reliably now.
- **Ticker died silently** on an uncaught `GameError` — `tools/serve_and_smoke_v1` now catches all
  exceptions, logs to `ops/ticker_errors.log`, and keeps ticking.
- **Two public-surface security holes** — `POST /api/game/dev/reset_world` (unguarded destructive
  world-wipe) and `GET /api/ops/events_since` (no auth) are now gated. Verify with
  `python -m tools.public_surface_exposure_gate_v1 --base <url>`.

## Open / known gaps
- **Never publicly deployed** — only local + ngrok demos. No real users / retention data yet.
- **Studio: first paid AI delivery — money-path PROVEN deliverable, hardening open** — `custom_ai` is in
  the catalog `template_ids()` AND `generators.GENERATORS`, so `POST /intake product_id=custom_ai_v1`
  succeeds (was 400 unknown_template). **P0.9 CLOSED (v640)**: `tests/test_studio_custom_ai_http_e2e_v1.py`
  proves over real HTTP that `/intake`→`/pay run_e2e=true`→`bundle_verify:ok` + an export ZIP on disk,
  with `ANTHROPIC_API_KEY` UNSET so the deterministic scaffold fallback delivers the paid order.
  **P0.10 fail-soft DONE (v641)**: `studio/generators._gen_custom_ai` now resolves an AI mode (no key →
  deterministic scaffold; key + `anthropic` missing → explicit `ai_config_error`; live failure →
  transparent `fallback_after_ai_error`) and stamps `ai_mode.json` in every deliverable
  (`tests/test_studio_custom_ai_fail_soft_v1.py`). **P1.1 boundary DONE (v642)**: Studio no longer imports
  Game — it emits via `studio/revenue_outbox.py`; `game.mvp.reward_pool.ingest_studio_revenue_outbox`
  reads it idempotently (`test_layer_separation_contract_v1` whitelist is now EMPTY). **Studio UI AI-mode
  badge DONE (v653)**: `/studio/order/status` returns `ai_mode` (`studio/ai_mode_status.py`) and
  `studio/ui/customer.html` shows a truthful badge — never claims live AI when the scaffold ran
  (`tests/test_studio_ai_mode_badge_v1.py`). Still OPEN: payments default to the stub/local marker
  adapter (real Stripe code exists, no production proof — P1.3/P1.4, blocked on owner secrets).
- **Telegram mini-app is built but the local stack does not serve it** (`clients/telegram_mini_app/`
  exists; no proxy/serve route). Needs a route + a BotFather bot + public HTTPS.
- **Canonical player client split-brain — RESOLVED for launchers + smoke** (was P0.4; see
  PLAYER_CANONICAL_ENTRYPOINT.md): the official client is `aurion_web/play.html`.
  - **P0.2 FIXED (v639)**: `AURION_PLAY.cmd` (v637) AND `RUN_PUBLIC_BETA.cmd` (v639) now launch the
    canonical single-origin stack and open `/play.html`. `serve_and_smoke_v1` gained `--bind` so public
    beta can serve `0.0.0.0` (LAN) while backends stay loopback. `START_AAA_PORTAL.cmd` remains a
    legacy/dev static portal (no `/api`) — not a player path.
  - **P0.4 FIXED (v639)**: `tools/aurion_online_smoke_v2.py` now asserts `canonical_player_ui`
    (`GET /play.html` 200 + play markers); the old `/game` check is kept as `legacy_game_ui`.
  - **P0.3 still OPEN**: `tools/ui_runtime_flow_gate_v1.py` still tests `/game/` (legacy web_ui). It is
    explicitly a legacy web_ui gate now; the player path is guarded by the new golden-loop gate below.
  - Guard: `tests/test_canonical_player_route_v1.py` (CANONICAL_PLAYER_ROUTE_PASS).
- **Browser/served golden-loop gate — ADDED (v640, P0.5)**: `tools/play_html_golden_loop_gate_v1.py`
  boots the REAL single-origin stack (play.html + /api one origin) and drives
  build→train→scout→raid→reports, asserting truth at each step (farm built, militia credited, raid on
  an NPC, feed populated). Verdict `PLAY_HTML_GOLDEN_LOOP_PASS`; reports in
  `reports/play_html_golden_loop_v1.{json,md}`; CI guard `tests/test_play_html_golden_loop_v1.py`.
  **Real-browser DOM-click gate DONE (v652)**: `tools/play_html_browser_gate_v1.py` opens `/play.html`
  in real Chromium (Playwright), clicks the server-driven action button, and asserts the world advances
  + the feed populates IN THE DOM (`PLAY_HTML_BROWSER_LOOP_PASS`); CI wrapper
  `tests/test_play_html_browser_click_loop_v1.py` (skips cleanly when no Chromium). The flow-driven
  variant is `tools/play_html_golden_loop_gate_v2.py`.
- **Launcher ticker + world liveness — RESOLVED (v639/v651)**: both `AURION_PLAY.cmd` and
  `RUN_PUBLIC_BETA.cmd` launch the single-origin stack with the in-process `--ticker`; the ticker writes
  `ops/ticker_heartbeat.json` and `status.world_progress` (`game/mvp/world_progress_v1`, deterministic —
  no wall-clock) surfaces mode/tick/last_tick_error, with play.html showing an explicit frozen-world
  warning instead of a silent stall (`tests/test_ticker_status_v1.py`).
- Server-side onboarding `advance` auto-apply of BUILD/TRAIN does not actually build (resource/dedup
  timing) — the web coach intentionally drives real `quick/build` / `quick/train` instead (which work).
- Most of the ~15 game systems (PvP, DAO, Mafia, Hero, Research, markets, alliances, …) are **wired
  but not finished** — backend handlers exist, player-facing UI does not.

## Open Alpha v666 (2026-06-25)

- **Automated phases A→G:** `OPEN_ALPHA_PHASES_AUTOMATED_COMPLETE` — see
  `reports/releases/OPEN_ALPHA_PHASES_COMPLETE_V666.md` and `reports/V666_REPO_HYGIENE.md`.
- **First / second / loot loops:** automated PASS (golden loop, deep progression autoplayer, market/dungeon/salvage/craft quick routes).
- **Phase B human playtest:** protocol `reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md`; v666 packet
  `reports/playtests/HUMAN_PLAYTEST_5P_V666.md` — **awaiting real testers**.
  Readiness gate: `python -m tools.phase_b_readiness_gate_v1` → `PHASE_B_READINESS_READY` (does not claim human pass).
- **Public deploy / Stripe sandbox:** still owner-blocked (no production proof).

## Local-run notes
- Windows firewall popup may appear on first run (local server on 127.0.0.1).
- If a port is in use, kill stray `serve_and_smoke` processes first (zombies racing the same workdir
  cause `WinError 5` on the atomic state write).
- UI is desktop-first; mobile layout is functional but not polished.
