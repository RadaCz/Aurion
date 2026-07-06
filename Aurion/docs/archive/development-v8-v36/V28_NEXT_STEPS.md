# V28 Next Steps

V28 is the start of the UI consolidation freeze. The correct next work is still `/game/` player readability, not new gameplay systems.

## Recommended v29

`GAME_SCENE_CSS_EXTRACT`

Goal: move the large injected scene-director CSS from JavaScript into a dedicated CSS file while keeping the same DOM contract and tests.

Priority:

1. create `clients/game_api/web_ui/ui/modules/ui_scene_director_v28.css`,
2. keep JavaScript responsible only for scene state and DOM classes,
3. add gate proving the CSS is loaded relative to `/game/`,
4. verify Village / Map / Quests / Reports / More remain isolated,
5. keep service.py and tick_runner.py unchanged.

## Manual browser check before v29

1. Open `/game/`.
2. Verify `!!window.AurionSceneDirector === true`.
3. Verify `document.body.getAttribute('data-scene')` returns a scene name.
4. Click every scene tab.
5. Confirm there is one dominant scene and advanced systems stay in More.
6. Capture only red console errors as P0/P1 evidence.

## Still blocked until human proof

- fun,
- retention,
- final visual quality,
- public beta confidence.

Automation can prove flow and UI contracts. A human still has to prove clarity and motivation.
