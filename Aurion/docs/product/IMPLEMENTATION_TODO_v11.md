# Implementation TODO v11 — Expedition / dungeon UI (2026-06-28)

> **North star:** [VERTICAL_SLICE_1_0.md](../VERTICAL_SLICE_1_0.md) steps 6–7  
> **Spec:** [EXPEDITION_DUNGEON_SPEC.md](EXPEDITION_DUNGEON_SPEC.md)  
> **Prior:** [v10](IMPLEMENTATION_TODO_v10.md) ✅ combat tactics + replay

## Priority matrix

| P | ID | Task | Status |
|---|-----|------|--------|
| P0 | EXP1 | Map POI panel — "Send hero on expedition" when expedition node nearby (`EXPEDITION_SEND`) | ✅ |
| P0 | EXP2 | Hero travel state — map/HUD march; toast on `EXPEDITION_ARRIVED` | ✅ |
| P0 | EXP3 | `aurion_web/js/expedition.js` — text modal, `EXPEDITION_CHOOSE`, poll `/api/game/expeditions/*` | ✅ |
| P0 | EXP4 | Notification banner: "Hero arrived — Start expedition" → `EXPEDITION_START` | ✅ |
| P1 | EXP5 | Complete: dungeon key toast + HUD `dungeon_keys` badge | ✅ |
| P1 | EXP6 | Dungeon POI: key gate; tactic picker + `DUNGEON_RAID` | ✅ |
| P1 | EXP7 | Link spec to VERTICAL_SLICE step 6–7 | ✅ |
| P2 | EXP8 | i18n EN/CS for expedition strings | ✅ |
| P2 | TEST-EXP | `tests/test_expedition_dungeon_ui_v1.py` + dev/gate lanes | ✅ |

## Done-when

| ID | Done when |
|----|-----------|
| EXP1 | `data-testid="expedition-send-btn"`, `EXPEDITION_SEND` in expedition.js |
| EXP3 | `data-testid="expedition-modal"`, `EXPEDITION_CHOOSE` wired |
| EXP4 | `data-testid="expedition-arrival-banner"` |
| EXP5 | `data-testid="dungeon-key-hud"` on hero portrait |
| EXP6 | `openDungeonRaidModal`, key gate on tier ≥ 3 |

**Rule:** implement → `python tools/run_dev_tests_v1.py` → mark ✅

## Gaps (backend follow-up)

- `active_expeditions` is now projected on `/api/game/status`; `/api/game/expeditions` remains the detail/fallback read.
- Scene choice `label_key` for full CS translation of template text
