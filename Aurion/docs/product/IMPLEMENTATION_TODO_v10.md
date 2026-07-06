# Implementation TODO v10 — Vertical Slice combat surfacing (2026-06-28)

> **North star:** [VERTICAL_SLICE_1_0.md](../VERTICAL_SLICE_1_0.md)  
> **Spec:** [COMBAT_TACTICS_SPEC.md](COMBAT_TACTICS_SPEC.md)  
> **Prior:** [v9](IMPLEMENTATION_TODO_v9.md) ✅ backend surfacing

## Priority matrix

| P | ID | Task | Status |
|---|-----|------|--------|
| P0 | VS1 | Link VERTICAL_SLICE_1_0 from CURRENT_SCOPE as north star | ✅ |
| P0 | TAC1 | Pre-attack modal: squad + tactic picker → POST raid with `attacker_tactic` | ✅ |
| P0 | TAC2 | Defender tactic panel (wall/barracks): `SET_DEFAULT_DEFENSE_TACTIC` + preview | ✅ |
| P0 | REP1 | Battle replay viewer in Reports — fetch `replay_view_v1`, render turn steps | ✅ |
| P1 | REP2 | After raid resolve, auto-prompt "Watch replay" CTA | ✅ |
| P1 | PVE1 | NPC tile attack from target_deck with tactic flow | ✅ |
| P1 | LOOT1 | Post-battle loot toast → salvage/craft (verify VS step 6) | ✅ partial |
| P2 | DUN1 | Dungeon tier 1 entry + report link | ✅ partial |
| P2 | REG1 | Register: player name, village, faction, spawn — verify onboard | ⬜ partial |
| P2 | VS-HUD | Optional VS1 checklist HUD from S.status | ✅ |
| P2 | TEST1 | `tests/test_vertical_slice_combat_v1.py` + dev/gate lanes | ✅ |
| P2 | DOC1 | COMBAT_TACTICS_SPEC + GDD combat row → C | ✅ |

## Done-when

| ID | Done when |
|----|-----------|
| TAC1 | `openAttackModal`, `data-testid="tactic-picker"`, `attacker_tactic` in raid body |
| TAC2 | `defense-tactic-panel`, `POST /api/game/player/set_default_defense_tactic` |
| REP1 | `openReplayViewer`, `data-testid="replay-step-list"`, `/api/game/replay/` |
| REP2 | `promptWatchReplay` after new `RAID_RESULT` in feed |
| VS-HUD | `#vsProgressWidget`, steps 1–8 from VERTICAL_SLICE |

**Rule:** implement → `python tools/run_dev_tests_v1.py` → mark ✅

## Next session

1. **REG1** — wire spawn/faction/name into onboard overlay steps 1–2
2. **DUN1** — dungeon replay uses expedition schema; unify viewer
3. **Canvas replay** — animate frames on map micro-grid
4. **Status SSOT** — expose `tactics_presets` on `/api/game/status` (avoid tile_explain round-trip)
