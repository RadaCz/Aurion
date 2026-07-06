# V27 — Public `/game/` Prefix Asset Hardening

## Purpose

Real browser/ngrok testing showed that the player page can pass local/static gates while still producing public-console 404 noise when `/game/` is opened through the single-domain route.

Root cause: assets referenced from `/game/` must be prefix-safe. A root-absolute URL such as `/ui/modules/...` or `/assets/generated/...` is a portal-root URL in the public single-domain model. A relative URL such as `ui/modules/...` becomes `/game/ui/modules/...` in the browser and is then stripped to `/ui/modules/...` by the game reverse proxy route.

## Changes

- Stage shell script is loaded as `ui/modules/ui_stage_shell_v26.js`, not `/ui/modules/ui_stage_shell_v26.js`.
- Asset manifest fetches use `assets/generated/manifest.json`, not `/assets/generated/manifest.json`.
- Web and Telegram static surfaces keep parity for the manifest fetch path.
- Added `tools/public_game_prefix_asset_gate_v1.py` with JSON/MD/HTML evidence.
- Added `RUN_PUBLIC_GAME_PREFIX_ASSET_GATE.cmd` and `.sh`.
- Added `public_game_prefix_assets` phase to `tools/auto_closed_alpha_candidate_v1.py`.

## Verdict

`PUBLIC_GAME_PREFIX_ASSETS_PASS`

## Contract

Inputs:

- `clients/game_api/web_ui/index.html`
- `clients/game_api/web_ui/ui/modules/ui_stage_shell_v26.js`
- web and Telegram `ui_map.js` / `ui_core_impl.js`
- fallback `assets/generated/manifest.json`
- local reverse-proxy route contract

Outputs:

- static score 0-100
- `PUBLIC_GAME_PREFIX_ASSETS_PASS / NEEDS_POLISH / BLOCKED`
- JSON/MD/HTML evidence under `reports/public_game_prefix_assets/`

Invariants:

1. `/game/` must load the stage shell through a relative script path.
2. `/game/` must not depend on root `/ui/...` for player assets.
3. UI asset manifest fetches must be relative to the game UI route.
4. The gate must not call mutating API endpoints.
5. The gate must not mutate Core, game truth-state, service.py, or tick_runner.py.

Determinism:

- Static mode is deterministic.
- Optional `--base-url` is read-only ops diagnostics.
- No random, no wall-clock truth, no command mutation.

Side effects:

- Writes only report artifacts under `reports/public_game_prefix_assets/`.
- Updates docs/status/manifest/freeze metadata.
