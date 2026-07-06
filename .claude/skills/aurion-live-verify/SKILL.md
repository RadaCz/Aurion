---
name: aurion-live-verify
description: Boot the real AURION game stack in Claude Preview (port 8099) and verify a player-facing change in the live DOM — play.html screenshots time out, so this uses DOM/console evidence instead. Use after any change to aurion_web/, clients/game_api routes, or game systems with UI effects; or when the user says "pusť hru", "ověř to živě", "check it in the browser".
---

# AURION live verify

Automated tests prove contracts; this proves the player actually sees it. The preview config (`.claude/launch.json`, server name `aurion`) boots the real single-origin stack via `_preview_launch.py`: `tools.serve_and_smoke_v1 --serve-port 8099 --ticker --ticker-interval 3 --hold`, chdir'd into `Aurion/`. Same engine, real workdir, live ticker.

## Boot

1. `preview_start` with name `aurion`. If it was already running and you changed **backend** code (`game/`, `clients/game_api/`), stop and start it again — Python doesn't hot-reload. Pure `aurion_web/` JS/CSS/HTML edits only need a page reload.
2. Check server health: `preview_logs` — expect the smoke steps to pass and the ticker heartbeat; errors about ports/`WinError 5` mean zombie processes: run `AURION.cmd stop` in `Aurion\`, kill stray `serve_and_smoke` python processes, restart.
3. Navigate/reload with cache busting — stale JS is the #1 false negative here:
   `preview_eval`: `window.location.href = 'http://127.0.0.1:8099/play.html?v=' + Date.now()`

## Evidence rules (this page is special)

- **Do not use `preview_screenshot` on play.html** — heavy SVG scene, the screenshot times out. Evidence = `preview_snapshot` (a11y tree: texts, buttons), `preview_eval` (DOM queries, `window.__lastStatus`), `preview_inspect` (specific CSS values), `preview_console_logs`, `preview_network`.
- The client keeps the last `/api/game/state` payload on `window.__lastStatus` — use it to assert backend truth reached the client:
  `preview_eval`: `(() => { const s = window.__lastStatus; return {tick: s?.tick, resources: s?.resources, feed: s?.player_feed?.slice(0,3)}; })()`
- The world advances every ~3s (ticker). For "X happens after a tick" checks, read the tick number, wait via a second eval later in the turn, and compare — don't assume instant.

## Standard verification pass

1. **Console clean:** `preview_console_logs` level `error` — no *new* errors (note pre-existing ones before your change if possible).
2. **Network sane:** `preview_network` filter `failed` — no new 4xx/5xx. A 403 `disabled_by_vertical_slice` on a hidden system's endpoint is by design, not a bug.
3. **Your change visible:** `preview_snapshot` or targeted `preview_eval` asserting the new element/copy/value. Player copy must come from i18n keys (`en.js`) — literal hard-coded strings in the DOM are a defect even if they look right.
4. **Golden loop unbroken** (for anything touching the core flow): drive build → train → map → raid → report through real clicks (`preview_click` on the primary CTA / taskmaster action) and assert after each step via `__lastStatus` (queue running, troops credited, report in feed). The server-driven gate equivalent is `python -m tools.play_html_golden_loop_gate_v1` — run it when the in-browser pass is ambiguous.
5. **TCF spot-checks** (UI changes): exactly one gold/primary CTA visible; map shows skeleton not a blank spinner while loading; no "proof/verifiable/forensic" wording in player-facing copy; victory overlay only on actual victory.
6. **Fresh-player state** when the change affects onboarding/first session: new guest via `http://127.0.0.1:8099/play.html?onboard=1` after clearing storage — `preview_eval`: `(() => { localStorage.clear(); sessionStorage.clear(); return 'cleared'; })()` then cache-busted reload.

## Judging feel vs. correctness

You can verify *correctness* alone (values, flows, absence of errors). You cannot verify *fun/feel* — balance pacing, juice, readability judgments belong to Radek. When a change is feel-adjacent, verify mechanics, then hand him a one-line "spusť `AURION play` a zkontroluj X" pointer instead of declaring it good.

## Report format

State: server booted (or reused), what was asserted and how (eval/snapshot), console/network status, and any pre-existing noise you excluded. DOM evidence quoted beats "it works".
