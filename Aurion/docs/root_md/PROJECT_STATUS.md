# Aurion Status by Layers (LOCKED_GREEN line)

> **Historický snapshot — nepopisuje současný stav.** Aktuální stav: [../STATUS.md](../STATUS.md), produktová pravda: [../product/PRODUCT_TRUTH.md](../product/PRODUCT_TRUTH.md). (DAO/P2E níže je odložená vize, ne současný cíl; porty 8088/8098 jsou legacy éra.)

## AURION CORE (zamčený základ / kontrakty / determinismus): 100 %
Core je hotový a zamčený.

## AURION STUDIO (intake → demo → pay → full → export + HTTP API/UI): 95 %
Provozně OK, zamčeno. UI je admin panel a nebude se leštit.

## Cíl: hra (DAO P2E)
Infrastruktura je nástroj. Vývojový čas jde do hry.

## GAME BASELINE FREEZE (P0)
- baseline_v1 exists: `game/golden/baseline_v1.json` (seed=1, ticks=60)
- VERIFY_GAME enforces golden baseline (build fails on gameplay semantic drift)
- Ticker strict mode exists and PROD stack forces `AURION_TICKER_STRICT=1`
- Release label: `game_baseline_v1_locked`
- Baseline SSOT for workdir bootstrap is `tools/game_tick_runner.py --init`

## ALPHA checkpoint
ALPHA: Hero + Fast Expedition Inbox = DONE (v103)

## GOLD_WEB_TEST_READY checklist (freeze target)

- [x] Single-origin Web UI + API on one port (no CORS)
- [x] DEV Web Mode: profile switch + optional token header
- [x] Dev Console: last commands/reports + last error
- [x] Onboarding "First 60 seconds" panel
- [x] Golden SMOKE button (status → state → command → reports)
- [x] Content: expedition templates catalog has more than 2 items

WEB_TEST_READY = true

Primary web-dev workflow:

- RUN_WEB_STACK.cmd (or RUN_WEB.cmd)
- open http://127.0.0.1:8098/
- pick DEV profile if outside Telegram
- use Home Expedition panel (one-click Send / Open)
- server-side smoke: GET /api/smoke?player_id=tg_123

When all checks stay green: freeze snapshot tag **GOLD_WEB_TEST_READY** and keep future work focused on gameplay/UX.

## V38 STATUS NOTE
- Added OPS-only balance loop: tools/balance_loop.py
- Added blackout history JSONL: game_work_blackout/ops/blackout_history.jsonl
- Added Windows scripts: VERIFY_BALANCE_LOOP.cmd, VERIFY_BALANCE_SOAK_LOOP.cmd
