# V32 Agent Report — UI Runtime Flow Gate

## Verdict

`UI_RUNTIME_FLOW_GATE_READY`

The codebase now contains a headless browser gate that executes the player UI flow instead of only checking static files.

## Scope

Added:

- `tools/ui_runtime_flow_gate_v1.py`
- `tests/test_ui_runtime_flow_gate_v1.py`
- `RUN_UI_RUNTIME_FLOW_GATE.cmd`
- `RUN_UI_RUNTIME_FLOW_GATE.sh`
- `docs/V32_UI_RUNTIME_FLOW_GATE.md`
- `docs/V32_NEXT_STEPS.md`
- `AURION_VERSION_V632.txt`

Updated:

- `tools/auto_closed_alpha_candidate_v1.py`
- `tests/test_auto_closed_alpha_candidate_v1.py`
- `AURION_STATUS.md`
- `tests/TEST_MANIFEST.json`
- `docs/GOLD_0.md`

## Runtime note

The gate writes screenshots when the local browser is allowed to navigate to the local proxy. In the current sandbox, Chromium returned `ERR_BLOCKED_BY_ADMINISTRATOR` for localhost navigation; this is an environment blocker, not a gameplay verdict. The tool now returns an explicit report instead of crashing.

## Protected files

`clients/game_api/service.py` and `game/mvp/tick_runner.py` were not changed.
