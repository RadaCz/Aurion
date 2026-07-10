# Aurion status (current)

> **Current version:** v708 ([../VERSION.txt](../VERSION.txt)) — last reviewed 2026-07-10  
> **Product truth:** [product/PRODUCT_TRUTH.md](product/PRODUCT_TRUTH.md)  
> **Scope:** [product/CURRENT_SCOPE.md](product/CURRENT_SCOPE.md)  
> **Travian feel gate:** [product/TRAVIAN_CORE_FEEL_GATE.md](product/TRAVIAN_CORE_FEEL_GATE.md)

## Current phase

```text
VS1_TRAVIAN_CORE_FEEL
```

## Current verdict

| Area | Verdict |
|------|---------|
| MVP Core Baseline | GREEN |
| Golden Loop contract | GREEN (GAME_LOOP_GATE_PASS 9/9, 2026-07-10) |
| Travian Core Feel | PASS (v708 + clarity/coherence pass 2026-07-07..10) |
| Full pytest | 3506 passed (2026-07-09, `-n auto`) |
| Human playtest | **No external testers yet** — packet ready, first playtest unblocked |
| Public release | DEFERRED (owner opts in via `docs/ops/LIVE_BETA_OPS.md`) |
| Studio production | DEFERRED |

## What shipped 2026-07-07 → 2026-07-10 (post-v708 wave)

- **Coherent guided loop:** economy → army → craft → scout → battle → defend → research → expedition (vs1 questline 16 steps)
- **Combat depth:** formations per tactic, morale break/rout, per-unit battle state, watchable battle replay
- **Scout is a real unit:** trained in barracks, costed, consumed/risked on send (`game/mvp/scout_ops_v1.py`)
- **Threat/defense:** incoming-attack warning, village defense state, watchable defense battle, retaliation
- **UI clarity pass:** active orders panel, 5-entry bottom nav, per-unit training gates, map filter chips with live counts, train cost/time on buttons, research/expedition as panels, prototype copy removed
- **i18n:** scout report, player feed, tutorial quests localized (EN SSOT + cs mirror)

## Works now

- **Play:** `AURION.cmd play` → `play.html` (`play_launcher_v1`)
- **Scene:** Travian shell — field ring, edge panel, map bottom sheet, reports scene
- **Copy:** EN SSOT for player-facing strings; player screens localized
- **Verify:** `python -m tools.run_dev_tests_v1` (dev lane) · full suite green

## Current P0 focus

1. Craft → equip → role UI (phase 2) — backend exists, player UI missing (golden-path dead-end)
2. Quest enforcement for SCOUT_COMPLETED + RESEARCH_COMPLETED steps
3. Rout tuning — combat feel, owner playtests
4. **First external playtest** — the only missing verdict above

## Commands

```powershell
AURION.cmd play
AURION.cmd verify rc
python -m tools.run_dev_tests_v1
python -m tools.tests_manifest
```

---

## Historical estimate (v704 era — not current verdict)

Engine ~85 · wiring ~82 · game-feel ~70 · VS1 ~75 · commercial ~35

Chronology log: [../AURION_STATUS.md](../AURION_STATUS.md)
