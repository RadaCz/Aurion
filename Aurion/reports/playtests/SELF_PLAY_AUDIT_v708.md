# Self-play audit v708 — Travian parity plan Phase 0 exit

**Date:** 2026-06-30  
**Method:** Code + autoplayer gates (`run_dev_tests_v1`, `deep_progression_autoplayer_v1`, new v708 wiring tests)  
**Verdict:** `TRAVIAN_CORE_FEEL_PASS` — core loop credible; day-7 surfaces wired.

---

## Phase 0 (F0) — done

| ID | Item | Status |
|----|------|--------|
| F0-1 | Quick build = instant label when queue empty | `taskmaster.instantBuild` + `buildQueue.instantHint` |
| F0-2 | Post-raid report ≤1 refresh cycle | Faster `scheduleReplayPromptPoll`, `creditCombat` on march return |
| F0-3 | Solo VS1 checklist | This audit + TCF gate PASS |
| F0-4 | Second loop hour-1 | `deep_progression_autoplayer_v1` thresholds (market/dungeon/salvage/craft ≥1) |
| Cut | v708 | `VERSION.txt`, STATUS, TRAVIAN_CORE_FEEL_GATE |

---

## Phase 1 — Travian day-7 surfaces

| ID | Feature | v708 |
|----|---------|------|
| T1-1 | Marches panel | `marches_dock.js` on village edge |
| T1-2 | Market UI | Existing `market.js` modal |
| T1-3 | Troop send dialog | `openAttackModal` + `renderTroopMatrix` |
| T1-4 | Map filters | owned / fog / dungeon + existing NPC/oasis |
| T1-5 | Notification center | `notifications.js` + player_feed combat |
| T1-6 | Research unhide post-VS1 | `vsUiHidden` progressive after `first_combat_done` |
| T1-7 | Worker tooltip | `villager.poolTotalHint` when alloc disabled |

---

## Phase 2 — moat

| ID | Item | v708 |
|----|------|------|
| A2-1 | Tactics default-on | All raids via `interceptRaidFlowAction` → modal |
| A2-2 | Replay scene-first | `reports-scene-hero` + faster poll |
| A2-3 | Dungeon hour-1 | deep_progression gate |
| A2-4 | Hero paper doll | Existing `hero-paper-doll` in army.js |
| A2-5 | Season map pressure | `map-season-pressure` strip after first combat |

---

## Phase 3–5

- **Social:** Kingdom hub territory card, social leaderboard modal, mafia/research progressive unhide
- **Live:** `docs/ops/LIVE_BETA_OPS.md`, `world_scale` config keys
- **Polish:** Optional WebAudio (`localStorage aurion.sfx=1`), mobile touch min-height 44px

---

## Still not Travian-parity (honest)

- Full alliance forum, CP multi-village, battle sim, 20yr art polish
- Large shared world scale (config ready; VPS deploy owner-triggered)
