# V29 — Village First Scene Polish

Status: `SCENE_POLISH_READY` as part of the v31 combined polish pack.

Purpose: make the Village scene read as the first playable strategy loop, not as a raw build/debug panel.

Implemented:

- `#aurionVillageFirstScenePolish` is injected into `#villageSceneCard`.
- The player sees a three-step loop: pick a pad, start one build, continue outward.
- Scene buttons route through `AurionSceneDirector` or the existing stage shell.
- No backend call, game-state write, Core import, tick mutation, proof mutation or daemon was added.

Contract:

- Inputs: existing `/game/` DOM, `#villageSceneCard`, scene director/stage shell objects.
- Outputs: player-facing Village guidance panel and deterministic DOM classes.
- Invariants: no fetch, no command endpoint, no DOM deletion, no truth-state mutation.
- Failure modes: missing panel id or missing script load fails `ui_scene_polish_gate_v1`.
