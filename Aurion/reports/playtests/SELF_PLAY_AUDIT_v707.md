# Self-play audit v707 — solo agent session (no external testers)

**Date:** 2026-06-30  
**Method:** Browser self-play + `open_beta_browser_gate_v1` + code audit  
**Verdict:** Playable loop works; Travian parity is partial — fixable without new systems.

---

## What works (Travian-adjacent)

| Area | Status | Notes |
|------|--------|-------|
| Field ring | Good | 18-slot ring, Fields/Village toggle, readable labels |
| Resource bar | Good | Wood/clay/iron/food + per-tick deltas |
| One-click build | Good | Taskmaster gold CTA → quick/build |
| Map tab | OK | Tiles load; golden loop reaches scout/raid in automation |
| Reports | OK | Battle feed exists after combat |
| VS1 gating | OK | DAO/mafia hidden; combat-first quest chain now loads |

---

## P0 found in self-play (fixed this session)

| Issue | Root cause | Fix |
|-------|------------|-----|
| Quest modal CTAs dead-end | `questCta()` only `switchTab` | Bridge to `doFlowAction` / market / gear / dungeon |
| 6+ claim quests before first raid | `tutorial_v2` chain | New `tutorial_vs1` on VS1 beta/start |
| Dual gold CTAs (Claim + Build) | `claim_reward` competed with build in inspector + taskmaster | `flowPrimaryAction` skips claim during economy/combat phases; taskmaster claim link suppressed |
| Taskmaster hidden after modals | Stale backdrop in `hasBlockingOverlay` | Fixed prior session in `next_action_chip.js` |

---

## P1 still weak vs Travian (honest)

| Gap | Travian | Aurion today | Solo-realistic fix |
|-----|---------|--------------|-------------------|
| **World map scale** | Large shared world, oases, valleys | Small demo grid, abstract biomes | Art/copy pass, not engine — defer VPS world |
| **Building interior** | Classic grid layout | Interior platform + ring — OK but less iconic | SVG polish on `aurion_web/assets/buildings/` |
| **Troop types** | Many units, counters | Militia-first VS1 | Enough for slice; add archer visibility later |
| **Alliance meta** | Core social loop | Hidden in VS1 (correct) | After fun PASS |
| **Pace / timers** | Clear queue, one clock | “~4 ticks” vs “instant tutorial” mismatch | Align copy: quick build shows instant in taskmaster when queue empty |
| **Multi-village** | Mid-game expansion | Single village demo | Deferred by design |
| **Premium feel** | 20 years polish | Functional ink-stroke SVG | Juice pass on reports replay + victory moment |

---

## Second loop (hour 1)

Backend quick routes exist. After this session:

- VS1 quest order: raid → salvage → craft → market → dungeon
- Autoplayer gate requires `market/dungeon/salvage/craft >= 1`

**Still risky:** dungeon keys may require expedition wiring — verify in next autoplayer run.

---

## Automation

```
open_beta_browser_gate_v1 → OPEN_BETA_BROWSER_PASS
pytest test_quest_cta_flow_bridge_v1 test_tutorial_questline_vs1_v1 → PASS
deep_progression_autoplayer_v1 → PASS (with second_loop thresholds)
```

---

## Recommendation (no friends needed)

1. **You** play 15 min after hard refresh (`Ctrl+F5`) on `play.html?v=v707`
2. If single CTA + raid in <15 min feels OK → cut v707 docs
3. Do **not** share publicly until solo session completes VS1 steps 1–7 without opening debug/quests modal
4. Studio/tunnel can wait until step 3

---

## Fun score (agent, not human)

| Metric | Score /10 | Note |
|--------|-----------|------|
| Looks like strategy game | 7 | Ring + resources sell it |
| First action obvious | 6→8 after fixes | Was dual CTA |
| Would play again (solo) | 6 | Needs raid juice + report speed |

**It can work.** The engine is not the blocker — quest routing and CTA priority were.
