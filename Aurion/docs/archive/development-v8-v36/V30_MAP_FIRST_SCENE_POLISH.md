# V30 — Map First Scene Polish

Status: `SCENE_POLISH_READY` as part of the v31 combined polish pack.

Purpose: make the Map scene a decision surface for nearby exploration instead of a dense technical grid.

Implemented:

- `#aurionMapFirstScenePolish` is injected into `#mapCard`.
- The player sees a three-step loop: select nearby, scout/travel, check the outcome.
- The map action area receives scene polish styling through the same UI-only module.
- No backend call, game-state write, Core import, tick mutation, proof mutation or daemon was added.

Contract:

- Inputs: existing `/game/` DOM, `#mapCard`, scene director/stage shell objects.
- Outputs: player-facing Map guidance panel and deterministic DOM classes.
- Invariants: no fetch, no command endpoint, no DOM deletion, no truth-state mutation.
- Failure modes: missing panel id or missing script load fails `ui_scene_polish_gate_v1`.
