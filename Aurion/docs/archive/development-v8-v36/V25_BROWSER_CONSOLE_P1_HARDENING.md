# V25 — Browser Console P1 Hardening

## Verdict

`BROWSER_CONSOLE_P1_HARDENED`

## Purpose

V25 closes the real browser-console P1/P2 issues found after the v24 synthetic player gates:

1. `Cannot set properties of null (setting 'innerText')` when `#selBox` is not present.
2. Avoidable `/health` 404 noise before stable API health endpoints.
3. Missing public `assets/generated/manifest.json` fallback under the game UI.

This is a browser hardening patch, not a new gameplay feature.

## Changes

- `clients/game_api/web_ui/ui/modules/ui_map.js`
  - Added null guards around all `#selBox` `innerText` writes.
- `clients/telegram_mini_app/static/ui/modules/ui_map.js`
  - Kept Telegram UI parity for the same null guard.
- `clients/game_api/web_ui/ui/ui_core_impl.js`
  - Health polling order is now `/api/game/health`, `/api/health`, then legacy `/health`.
- `clients/game_api/web_ui/assets/generated/manifest.json`
  - Added deterministic fallback asset manifest.
- `clients/telegram_mini_app/static/assets/generated/manifest.json`
  - Added deterministic fallback asset manifest for parity.
- `tools/browser_console_p1_hardening_v1.py`
  - Added static gate and optional read-only `--base-url` ops probe.
- `tests/test_browser_console_p1_hardening_v1.py`
  - Added regression tests for the known console-noise patterns.

## Determinism

Static mode is deterministic. Optional `--base-url` is read-only ops diagnostics and is not Core truth.

## Not changed

- No Core rewrite.
- No `service.py` growth.
- No `tick_runner.py` growth.
- No daemon.
- No token/NFT/DAO treasury/monetization.
