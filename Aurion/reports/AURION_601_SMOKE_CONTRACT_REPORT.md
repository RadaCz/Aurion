# AURION 601 Smoke Contract Report

## Scope

This version adds a deterministic Game API smoke/curl contract without changing game mechanics.

## Added

- `tools/game_api_curl_smoke_contract_v1.py`
- `tests/test_game_api_curl_smoke_contract_v1.py`
- `RUN_SMOKE_CONTRACT.cmd`
- `RUN_SMOKE_CONTRACT.sh`

## Contract

The smoke contract starts a local ephemeral Game API server, probes these HTTP endpoints, writes a JSON proof report, and prints a reproducible curl plan:

1. `GET /api/health`
2. `GET /api/game/health`
3. `POST /api/game/beta/start`
4. `GET /api/game/profile?player_id=...`
5. `GET /api/game/map?...`
6. `GET /api/game/map/tile_explain?...`
7. `GET /api/game/export?stage=MVP_READY&latest=1`

## Non-goals

- No new gameplay mechanics.
- No changes to `clients/game_api/service.py`.
- No changes to `game/mvp/tick_runner.py`.
- No auto-heal or self-modifying runtime behavior.

## Validation Commands

```powershell
RUN_SMOKE_CONTRACT.cmd
pytest -q tests/test_game_api_curl_smoke_contract_v1.py tests/test_test_manifest_v1.py tests/test_freeze_manifest_verify.py
```
