# V28 Agent Report — Game Scene Director

## Verdict

`GAME_SCENE_DIRECTOR_READY`

## Summary

V28 adds a UI-only scene director above the existing `/game/` monolith. It makes Village, Map, Quests, Reports and More behave as five controlled scenes instead of letting every legacy panel dominate the screen at once.

This is a strangler-refactor step: the old UI remains intact, but a new presentation authority starts controlling what the player sees.

## Files added

- `clients/game_api/web_ui/ui/modules/ui_scene_director_v28.js`
- `tools/ui_scene_director_gate_v1.py`
- `tests/test_ui_scene_director_v28.py`
- `tests/test_ui_scene_director_gate_v1.py`
- `RUN_UI_SCENE_DIRECTOR_GATE.cmd`
- `RUN_UI_SCENE_DIRECTOR_GATE.sh`
- `docs/V28_GAME_SCENE_DIRECTOR.md`
- `docs/V28_NEXT_STEPS.md`
- `reports/ui_scene_director/*`
- `AURION_VERSION_V628.txt`

## Files changed

- `clients/game_api/web_ui/index.html`
- `tools/auto_closed_alpha_candidate_v1.py`
- `tests/test_auto_closed_alpha_candidate_v1.py`
- `AURION_STATUS.md`
- `tests/TEST_MANIFEST.json`
- `docs/GOLD_0.md`

## Protected files

- `clients/game_api/service.py`: unchanged
- `game/mvp/tick_runner.py`: unchanged

## Verification scope

Cílená v28 vrstva: scene director gate, stage shell gate, browser console hardening, public prefix assets, status, manifest, freeze, determinism/import-boundary smoke.

Full pytest is not claimed from the sandbox environment.
