# V25 Agent Report — Browser Console P1 Hardening

## Status

`BROWSER_CONSOLE_P1_HARDENED`

## Root cause handled

The v24 bot stack passed, but the real browser console exposed frontend hardening gaps:

- null-unsafe `#selBox` writes in map UI,
- `/health` probed before stable API health endpoints,
- missing public fallback asset manifest under the web UI path.

## Implemented

- guarded all web and Telegram `#selBox` writes,
- moved `/api/game/health` and `/api/health` before legacy `/health`,
- added fallback manifests for web and Telegram static asset paths,
- added deterministic Browser Console P1 Hardening gate,
- integrated `browser_console` into the auto closed-alpha phase runner.

## Evidence

See:

- `reports/browser_console_p1_hardening/browser_console_p1_hardening_v1.json`
- `reports/browser_console_p1_hardening/browser_console_p1_hardening_v1.md`
- `reports/browser_console_p1_hardening/browser_console_p1_hardening_v1.html`

## Protected files

`clients/game_api/service.py` and `game/mvp/tick_runner.py` were not changed.
