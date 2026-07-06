# CEO Strategic Plan Phases (Executable)

This document maps the previously stated "Aurion survives / dies" plan into
concrete executable entrypoints in this repository.

## Phase 1 — Close Reality (TRUTH)
1.1 TRUTH API boundary
- Code: `aurion_core/truth_api.py`
- Tests: `tests/test_truth_api_smoke.py`, `tests/test_truth_firewall_imports.py`

1.2 Invariant gate foundation
- Economy offline checks: `tools/economy_invariants.py`
- Breaker tests: `tests/test_economy_invariants_breakers.py`

## Phase 2 — World Runs Without Player
2.1 NPC-only loop + metrics
- Runner: `tools/phase2_1_npc_only_loop.py`
- Metrics gate: `tools/phase2_1_metrics_gate.py`
- Windows: `PHASE2_1_NPC_ONLY.cmd`
- CLI: `AURION.cmd npc_only --workdir <wd> --ticks 120 --seed 1`
  - Gate: `AURION.cmd npc_metrics --workdir <wd>`

2.2 Tick determinism replay
- Runner: `tools/determinism_replay.py`
- CLI: `AURION.cmd replay --workdir <wd> --ticks 3`
- Phase wrapper (writes workdir reports): `tools/phase2_2_replay_proof.py`
  - CLI: `AURION.cmd replay_proof --workdir <wd> --ticks 3 --seed 1`

## Phase 3 — Player As Transaction
3.1 60s onboarding demo
- Runner: `tools/demo_new_player_60s.py`
- Windows: `DEMO_NEW_PLAYER_60S.cmd`
- CLI: `AURION.cmd demo60s --workdir <wd>`

3.2 Deterministic command submit
- Runner: `tools/command_submit.py`
- Test: `tests/test_command_submit_is_deterministic.py`

## Phase 4 — DAO Is A Brake (Guardrails)
- Guardrails: `game/mvp/dao_guardrails.py`
- Tests: `tests/test_dao_guardrails.py`

## Phase 5 — Studio Funds The System
- Manifest determinism: `studio/deliverables.py`
- Test: `tests/test_studio_manifest_is_deterministic.py`

## Phase 6 — Release Gate
- Lightweight gate: `tools/release_gate.py`
- Windows: `AURION.cmd release_gate`
- Test: `tests/test_release_gate_smoke.py`

## WORLD v1 — "Projít svět" (human conflict + economy + season)

Entry points
- Runner: `tools/world_v1_run.py`
- CLI: `AURION.cmd world_v1 --workdir <wd> --seed 1`
- Windows: `WORLD_V1.cmd [workdir]`

Smoke test
- `tests/test_world_v1_vertical_slice_tool_smoke.py`

WORLD v1 proof points (must remain true)
- Fog-of-war: scan produces `players.json:scan_journal` entries (audit trail)
- Intel economy: alliance members can share seen/scanned tiles when `world_config.json:intel.share_alliance_scans=true`
