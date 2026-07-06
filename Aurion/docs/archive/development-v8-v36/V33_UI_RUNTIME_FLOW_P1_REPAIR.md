# V33 — UI Runtime Flow P1 Repair

V32 finally ran the real headless browser flow on Windows and returned a useful fail-closed result:

- `single_scene_contract`
- `reports_loop_linked`

V33 does not add gameplay. It repairs those two UI-runtime issues in the presentation layer.

## What changed

### Scene Director hardening

`clients/game_api/web_ui/ui/modules/ui_scene_director_v28.js` now also controls legacy dashboard leftovers that were visible in the v32 screenshots:

- `dungeonNearbyBox`
- `inboxWrap`
- `inboxCard`
- `inventoryBox`
- `dungeonBox`
- `expeditionBox`

It adds `applyLegacyLeftoverLayout(scene)` and stronger `body[data-scene=...]` CSS so the active scene main panel stays visible even when legacy StageShell/layout rules race after late rendering.

### Reports loop copy

`clients/game_api/web_ui/ui/modules/ui_scene_polish_v31.js` now makes the Reports loop explicit:

- Result
- Proof
- Replay
- Next click

This targets the v32 `reports_loop_linked` runtime failure.

### Runtime gate contract fix

`tools/ui_runtime_flow_gate_v1.py` now requires the expected main panel per scene:

- Village -> `#villageSceneCard`
- Map -> `#mapCard`
- Quests -> `#questsCard`
- Reports -> `#reportsWrap`
- More -> one advanced main panel

It also avoids treating `visible_major_count=0` as fallback `99`, while still failing a scene that lacks its expected main panel.

## New static repair gate

Added:

- `tools/ui_runtime_flow_p1_repair_gate_v1.py`
- `tests/test_ui_runtime_flow_p1_repair_gate_v1.py`
- `RUN_UI_RUNTIME_FLOW_P1_REPAIR_GATE.cmd`
- `RUN_UI_RUNTIME_FLOW_P1_REPAIR_GATE.sh`

Verdict:

- `UI_RUNTIME_FLOW_P1_REPAIR_READY`

## Run order

```powershell
.\RUN_UI_RUNTIME_FLOW_P1_REPAIR_GATE.cmd
.\RUN_UI_SCENE_DIRECTOR_GATE.cmd
.\RUN_UI_SCENE_POLISH_GATE.cmd
.\RUN_UI_RUNTIME_FLOW_GATE.cmd
```

The first three are static/contract gates. The last one is the browser truth gate and should be rerun on Windows/Chrome/Edge.

## Scope

No Core change. No game truth-state change. No `service.py` growth. No `tick_runner.py` growth. No token/NFT/DAO treasury/payment/daemon work.
