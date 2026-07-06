# V28 Game Scene Director

Purpose: take the player-stage shell from v26 and make it a stronger UI authority over the existing `/game/` monolith without rewriting Core, service.py, tick_runner.py, or game truth-state.

## Why this exists

The browser can now load the game and the prefix asset paths are hardened. The remaining visible problem is layout ownership: legacy UI modules still render many panels independently, so a player can feel like they are inside a dashboard instead of one game scene.

V28 adds a presentation-only director over the old UI. It does not remove old panels. It only decides which scene is active and repeatedly reapplies that decision when late-rendered legacy panels appear.

## Added files

- `clients/game_api/web_ui/ui/modules/ui_scene_director_v28.js`
- `tools/ui_scene_director_gate_v1.py`
- `tests/test_ui_scene_director_v28.py`
- `tests/test_ui_scene_director_gate_v1.py`
- `RUN_UI_SCENE_DIRECTOR_GATE.cmd`
- `RUN_UI_SCENE_DIRECTOR_GATE.sh`
- `reports/ui_scene_director/*`

## Scenes

- Village: village scene and village home/build surfaces.
- Map: world map as the dominant surface.
- Quests: quest panels and first-day task list.
- Reports: activity, reports, replay/proof path.
- More: advanced systems such as hero, market, alliance and tick summary.

## Runtime behavior

- Adds `body.aurion-scene-director`.
- Sets `body[data-scene]` to one of `village`, `map`, `quests`, `reports`, `more`.
- Binds existing tab buttons instead of creating a competing navigation system.
- Hides non-active scene panels using deterministic classes and `hidden` attributes.
- Keeps advanced systems accessible through More.
- Uses `MutationObserver` and a bounded interval refresh because legacy modules render panels after initial load.
- Exposes `window.AurionSceneDirector` for manual browser verification.

## Guardrails

- No backend calls.
- No command endpoint calls.
- No Core mutation.
- No game truth-state mutation.
- No service.py or tick_runner.py changes.
- No token, NFT, DAO treasury, payment or daemon behavior.

## Verification

```powershell
RUN_UI_SCENE_DIRECTOR_GATE.cmd
```

Expected:

```text
GAME_SCENE_DIRECTOR_READY
scene_director_score: 100/100
failed_steps: []
```

Manual browser check:

```js
!!window.AurionSceneDirector
document.body.classList.contains('aurion-scene-director')
document.body.getAttribute('data-scene')
```

Then click Village / Map / Quests / Reports / More and verify that each tab has one dominant scene.
