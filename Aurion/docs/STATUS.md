# Aurion status (current)

> **Covers:** the current shipped verdict per gate (MVP/golden-loop/Travian-feel/playtest/release), what shipped in the latest wave, and the live P0 focus list. For strategic sequencing see `.agents/fable/PLAN.md`; for product scope see `product/PRODUCT_TRUTH.md`.

> **Current version:** v708 ([../VERSION.txt](../VERSION.txt)) — last reviewed 2026-07-12  
> **Product truth:** [product/PRODUCT_TRUTH.md](product/PRODUCT_TRUTH.md)  
> **Scope:** [product/CURRENT_SCOPE.md](product/CURRENT_SCOPE.md)  
> **Travian feel gate:** [product/TRAVIAN_CORE_FEEL_GATE.md](product/TRAVIAN_CORE_FEEL_GATE.md)

## Current phase

```text
VS1_TRAVIAN_CORE_FEEL
```

Execution order (owner master plan, 2026-07-12): gated programs — current gate is
**A1 first chapter** (internal-alpha readiness), then external playtests, then depth,
then social/season, then live. Deep-progress (gear) work is parked until its gate.

## Current verdict

| Area | Verdict |
|------|---------|
| MVP Core Baseline | GREEN |
| Golden Loop contract | GREEN (GAME_LOOP_GATE_PASS 9/9, 2026-07-10) |
| Travian Core Feel | PASS (v708 + clarity/coherence + first-15-min passes 2026-07-07..12) |
| Full pytest | 3549 passed / 5 skipped (2026-07-10, ×3 runs); dev lane green after every slice since (0 failed, 2026-07-12) |
| Release candidate | AURION_RELEASE_CANDIDATE_PASS (311 critical tests, 2026-07-11) |
| Human playtest | **No external testers yet** — packet ready, first playtest unblocked |
| Public release | DEFERRED (owner opts in via `docs/ops/LIVE_BETA_OPS.md`) |
| Studio production | DEFERRED |

## What shipped 2026-07-11 → 2026-07-12 (production-readiness + first-15-min wave)

- **Village tab crash fixed** — primary screen threw with no travels/expedition (default state)
- **Honest first-15 minutes:** resource bar shows the engine's real per-tick + true upkeep;
  just-queued builds acknowledged instantly; map mission banner routes to training when the
  player has no scouts; reject hints match the locked Crop Field identity
- **Economy:** troop-upkeep ratchet bounded to player supply, capped, decays
- **Localization debt closed:** 5 backend surface modules emitted hardcoded Czech
  (economy pressure, social, governance, alliance season, midgame) — now key+params, EN SSOT
- **Reports:** battle headlines use the deterministic threat name, not raw village ids
- **Contracts fixed:** alliance hub roster reads the real API shape; market-accept quest
  reads the field market.py actually writes; CLAIM_REWARD exactly-once locked under a race
- **Distribution safety:** public demo zip no longer bundles internal/private files;
  tester packet points at the real play URL; RC gate preserves failure detail
- **Studio gates:** deterministic request bodies + stable action lookup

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

1. **Finish the A1 first-chapter polish sweep** (in progress) — reports first-open,
   scout→raid→report on a healthy account, mobile pass on the main path
2. **Internal Alpha Ready** — fresh gates + full-chapter DOM walkthrough evidence,
   then 3 separate owner playthroughs
3. **First external playtest** — the only missing verdict above
4. Rout tuning — combat feel, owner playtests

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
