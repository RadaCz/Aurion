# V27 Agent Report — Public Game Prefix Asset Hardening

## Verdict

`PUBLIC_GAME_PREFIX_ASSETS_PASS`

## What changed

Real browser evidence showed two remaining public asset 404 classes after v26:

- `ui_stage_shell_v26.js` was loaded with a root-absolute `/ui/...` path.
- `assets/generated/manifest.json` could be requested from portal root instead of the `/game/` route.

V27 makes both paths public-prefix safe for the single-domain `/game/` model.

## Protected files

No change to:

- `clients/game_api/service.py`
- `game/mvp/tick_runner.py`

## Verification summary

- public game prefix asset gate: pass
- UI stage shell gate: pass
- browser console hardening gate: pass
- auto phase: `public_game_prefix_assets`: pass
- auto phase: `protected`: pass
- freeze manifest: pass
- compileall: pass
- JS syntax checks for changed JS files: pass

## Not claimed

This does not claim the game is fun, complete, or publicly beta-ready. It only proves that the known `/game/` public asset path mistakes are guarded.

## HTTP prefix probe

A local single-domain reverse proxy probe returned 200 for:

- `/game/ui/modules/ui_stage_shell_v26.js`
- `/game/assets/generated/manifest.json`

This verifies the exact public-prefix URLs that the browser should request from `/game/`.
