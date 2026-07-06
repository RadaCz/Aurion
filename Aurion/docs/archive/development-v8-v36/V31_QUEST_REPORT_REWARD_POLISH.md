# V31 — Quest / Report Reward Polish

Status: `SCENE_POLISH_READY`.

Purpose: connect quest goals, player reward moments, reports, proof and the next choice into a readable player loop.

Implemented:

- `#aurionQuestRewardPolish` is injected into `#questsCard`.
- `#aurionReportRewardPolish` is injected into `#reportsWrap`.
- The quest scene frames the first-day task list as one visible goal.
- The report scene frames every action as result -> proof -> next choice.
- Added `tools/ui_scene_polish_gate_v1.py`, tests, run scripts and the `ui_scene_polish` auto-gate phase.
- No backend call, game-state write, Core import, tick mutation, proof mutation or daemon was added.

Contract:

- Inputs: existing `/game/` DOM, `#questsCard`, `#reportsWrap`, scene director/stage shell objects.
- Outputs: player-facing Quest/Report reward panels and deterministic evidence reports.
- Invariants: no fetch, no command endpoint, no DOM deletion, no truth-state mutation.
- Failure modes: missing panel id, missing script load or network/command token in polish module fails the gate.
