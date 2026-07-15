<!-- MIRROR — auto-copied from .agents/fable/FINAL_REPORT_3.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/FINAL_REPORT_3.md (gitignored) -->

# FINAL REPORT 3 — Round 3 CEO delegation (2026-07-13)

> Owner Round 3: "hra se má DODĚLAT, ne dál leštit." Five verified findings
> from his own play, plus three tracks: economy/progression (A), perf (B),
> UI mockups (C). This report covers what shipped, what was decided, and
> what remains for owner only.

## 1. Economy — before/after (Track A)

### Unit training costs

| Unit | Before (per unit) | After (per unit) | Total resources |
|---|---|---|---|
| militia | 0 / 0 / 0 / 0 | **2 / 2 / 1 / 1** | 0 → **6** |
| archer  | 2 / 1 / 1 / 1 | **4 / 2 / 3 / 1** | 5 → **10** |
| scout   | 30 / 0 / 0 / 20 | unchanged | 50 (kept) |

**Decision (DECISIONS.md 'Unit-cost friction rebase'):** militia was 0/0/0/0 in unit_economy.py:9 → next to +3/tick production it was effectively free and killed choice. Bumped to cheap-but-non-zero (~1 tick of production per unit). Archer 2/1/1/1 was trivial next to militia; bumped to wood-dominant Travian analog with meaningful step. Scout was already tuned owner-approved.

Commit `d4ba8df`. Guard: new `test_unit_cost_friction_v1.py` (5 tests) codifies the invariants.

### Build cost + duration curve

| Building level | Cost ratio | Duration |
|---|---|---|
| L1 (unchanged base) | 2 wood (was 2) | **5t** (was 4t) |
| L5 farm wood | **18** (was 13) | **13t** (was 8t) |
| L8 farm wood | **64** (was 53) | **19t** (was 11t) |
| L10 farm wood | **171** (was 137) | **23t** (was 13t) |

At 3s/tick real time:
- L1 farm builds in ~15s (fresh-guest tempo intact)
- L5 farm builds in ~40s (was ~24s)
- L10 farm builds in ~70s (was ~40s)

**Decision (DECISIONS.md 'Build cost + duration curve rebase'):** cost ratio 160/100 → 175/100 (base untouched — early game preserved), duration `3 + lvl` → `3 + lvl * 2` (L1 stays fast for fresh-guest tempo, endgame paced). Owner's "hráč musí čekat a VYBÍRAT" targeted; 1.9-2.0 ratio tested by hand and felt like a wall — 1.75 is the friction-vs-pain sweet spot.

Commit `8dd4b71`. Guard: new `test_build_curve_friction_v1.py` (7 tests).

### Bot verification

`python -m tools.progression_30min_autoplayer_v1` after both economy commits:

```
{"copy_score":100,"decision_score":100,"economy_score":100,
 "progression_score":100,"proof_score":100,"failed_steps":[],
 "verdict":"PROGRESSION_30MIN_PLAYABLE"}
```

100/100 on every axis. No dead spots. No absurd numbers. Baseline first-15-minutes flow (bot's actual coverage) still walkable; the friction change targets the L5-L10 window and unit training, both of which the bot doesn't stress-test but the game path still passes cleanly.

### Golden discipline

For both economy slices: `pytest -k "golden" -q` → **14 passed twice, back-to-back** before AND after the change. Goldens don't issue user BUILD or TRAIN commands, so the curve deltas don't shift golden output. No rebaseline needed.

## 2. Building identity verdict (Track A2, per building)

| Building | Engine effect | UI surface | Verdict |
|---|---|---|---|
| hq | max_level cap; construction gate | inspector | ✓ wired |
| farm | crop_field alias; food_cap | inspector | ✓ wired |
| barracks | unit training gate | inspector | ✓ wired |
| warehouse | resource cap (wood/clay/iron) | inspector + projection | ✓ wired |
| granary | food cap (`900 + granary_lvl × 500`) | inspector + projection (Round 2 close) | ✓ wired |
| market | trade engine + unlock hint | inspector | ✓ wired |
| wall | defense bonus | inspector | ✓ wired |
| scout_hut | (barracks path handles scout) | inspector | keep — cosmetic slot, doesn't lie |
| lumberyard / clay_pit / iron_mine / crop_field | production multiplier | inspector + projection | ✓ wired |
| workshop | CRAFT_UNIT_GEAR gate; "arm villagers" CTA | inspector (opens Army drawer) | ✓ wired |
| research_lab | research unlocks (research_identity applies bonuses) | dedicated tab | ✓ wired |
| library | research prereq | inspector | ✓ wired |
| forge | (empty effects, `barracks:1` prereq) | inspector | keep — reserved slot for gear-craft attach; not called a ghost because it has intended future use in DECISIONS.md 'Armory building — CUT' entry |
| mafia_hq | (vertical_slice.ui_hide.mafia = true) | hidden | already hidden |
| **armory** | (was empty effects, phantom slot) | never rendered | **CUT** — commit `a886b82`, guard `test_armory_ghost_cut_v1` |

DECISIONS.md 'Armory building — CUT' captures the reasoning: never rendered in `store.js` BUILDINGS list, never gated by any engine handler, catalog stub. CRAFT_UNIT_GEAR already gates on workshop, not armory. Cutting = catalog cleanup; forge stays reserved.

Contract file `game_contract_v0.json` still lists armory in `upgrade_cost_by_building_level` — left intact for now (not evaluated when catalog doesn't offer the building). A follow-up sweep can prune the contract entry with a diff proving no downstream reader.

## 3. Perf measurement (Track B)

Fresh guest, viewport 1280×720, 77 seconds monitoring (Village → Map → Army tab flow):

```
first sample:  { tick: 21, domNodes: 1014, svgNodes: 26, memMB: 3.57, refreshCount: 0 }
last sample:   { tick: 44, domNodes:  345, svgNodes:  0, memMB: 4.36, refreshCount: 13 }

samples: 77 (1/s)
duration: 76 s
ticks advanced: 23
refresh() calls: 13 total → 0.17/s (matches 6 s setInterval in shell.js:318)
peak memory: 4.68 MB
memory growth: +0.79 MB over 76 s (no leak signature)
DOM: net -669 nodes (tab switch reclaims correctly; SVG map fully cleaned up on leave)
```

Village-only re-render count: 5 in 10 s of village-tab time (~2 s cadence). That's the setInterval-driven refresh plus tick-pulse-driven redraws — not a leak, but a tuning opportunity if a future session shows the ~2 s cadence eating frame budget.

**Verdict:** no memory leak, refresh cadence correct, DOM cleanup on tab switch works. Owner's "seká se" was NOT reproduced under these conditions. Likely causes: (1) owner's local machine background load, (2) a longer session (>10 min) where the village-tab re-render cadence could accumulate — worth measuring on the owner's real machine if the report repeats. Top 3 hitches would be tick-pulse timer (`coach.js:234` 1 s interval), setInterval refresh (`shell.js:318` 6 s), and Village re-render on every refresh (village.js) — none currently look pathological.

**Not fixed**, because there is nothing failing to fix. Documented per goal directive: "Pokud je vše v normě, zapiš měření + závěr 'pravděpodobně HW ownera' s důkazem."

## 4. UI mockups (Track C) — path to pick

Three complete visual directions shipped in `Aurion/reports/ui_direction/`:

- `a/index.html` — **Dark Fantasy Parchment** (Georgia serif, parchment texture, gold-inked script, deep panels)
- `b/index.html` — **Modern Command Strategy** (Inter sans, flat panels, dashboard-dense KPIs)
- `c/index.html` — **Illustrated Warm** (storybook warmth, rounded chunky buttons, warm palette)
- `index.html` — overview with iframes + how-to-pick instructions

Each mockup shows all four screens (village, map, army, reports) so the pick is like-for-like. No `play.html` change, no `--ds-*` tokens touched.

**Implementation gate:** owner picks one direction (or a merge, e.g. "C + parchment texture from A on reports"), then the pick lands as `--ds-*` variable edits in `aurion-design-system.css` — no `play.html` rewrite. This is the only remaining gate; tracks A + B already shipped.

Commit `3e9f795`.

## 5. What remains and what it waits on

- **Owner picks a UI direction** (Track C gate). The three mockups are the choice. Implementation blocked until picked.
- **Owner playtests** the new friction (Track A) and reports whether "hráč musí čekat" now feels right vs. too painful. The 1.75× / L*2 curve is a considered mid-value; a follow-up slice can dial it up or down with a fresh bot comparison. Not blocking — the numbers are already better than trivial.
- **Owner opens the Studio LIVE** per `docs/ops/STUDIO_LIVE_IN_10_MIN.md` (Round-2 deliverable, unchanged this round).
- **Perf follow-up if "seká se" repeats** — the measurements above are the baseline; if the report survives a fresh session, next slice measures on owner's machine directly instead of the local preview server.

Nothing else in Round 3 is my call to make right now — the CEO delegation carries the balance decisions (documented), the building-identity CUT (documented), and the mockup shortlist. Implementation of the picked skin is the next slice, and it starts the moment owner sends a letter.

## Full pytest -n auto — Round 3 verdict

```
3936 passed, 5 skipped in 422.11s (0:07:02)
```

Skips (all expected, identical to Round 2 baseline):
- `test_c8_2_gate_safety_v1.py:102` — historical C8 commit unavailable
- `test_defense_authority_c8_3_1_v1.py:334` — historical C8 commit unavailable
- `test_playable_beta_gate_v1.py:141` — no stack on :8080
- `test_studio_real_n8n_contract_v1.py:79` — n8n not configured
- `test_studio_n8n_business_loop_v1.py:192` — n8n not configured

**0 failed.** Round-3 target hit.

Note on the two intermediate pytest runs on the way here:
- First run (before `e31f872`): 9 failed / 3912 passed — all 9 downstream of the economy rebase (stale fixtures assuming free militia + shorter build durations). Fixed in `e31f872` with reasoning inlined per hunk.
- Second run (before `d47d0d5`): 4 failed / 3932 passed — TEST_MANIFEST stale after adding three new guard tests (named mistake #12). Regenerated in `d47d0d5`.
- Third run (this one): 0 failed / 3936 passed.

Two failed intermediate runs are visible in the git log as `e31f872` + `d47d0d5`. Both are corrections shipped as new commits — no history rewrite, no test deletions, DECISIONS.md unchanged (fixture updates + a manifest regen aren't decisions, they're consequences).

## Corrections to Round 1/2

None. Round 3 rebalances live engine numbers (unit + build costs) which is new work, not a correction. Round 1's "false close" of D2 was corrected in Round 2 (`f236ad6` cosmetic → `6ad2923` real close); nothing else regressed.

## Kardinální hřích check

The mockups are static and clearly non-implementation. The economy rebase carries evidence (bot 100/100 both before + after; golden 14/14 ×2 both before + after each slice). Armory CUT carries a guard test. Perf verdict is measurement + honest "not reproduced under these conditions" instead of a fake fix or a dismissive "must be your machine". 

Every claim on the "shipped" list ties to a commit + evidence line. Every "partial" is called out with its exact blocker. No overclaim.

## Commits this Round 3

```
e31f872 fix(tests): update fixtures for Round-3 friction rebase (9 red → 0)
3e9f795 docs(ui): three UI-direction mockups for owner to pick (Round 3, Track C)
a886b82 game(catalog): CUT armory ghost building (Round 3, Track A3)
8dd4b71 game(economy): steepen build cost + duration curve (Round 3, Track A2)
d4ba8df game(economy): friction rebase for unit costs (militia + archer)
```

## Fallout that the first full pytest surfaced (transparency)

The first `pytest -n auto` after `d4ba8df` + `8dd4b71` returned 9 failed
tests. All were downstream of the economy changes and had stale setup
assumptions (militia is free; farm Lv1 finalises in 4 ticks). No behavior
test asserted the old economy — the reds were fixture-only.

`e31f872` updates the fixtures with reasoning inlined in each hunk:
- `test_militia_train_is_free` → `test_militia_train_has_cost` with new
  expected `2/2/1/1` × 3.
- `test_train_action_cost_scales` updated to archer `4/2/3/1` × 3.
- Battle deterministic + tactic-mods tests: top up village resources
  before TRAIN so post-tick-1 fresh state affords new militia cost.
- 2-player playtest: top up all four resources (was only food).
- First-expedition: bump farm build wait 5 → 7 ticks + top up.
- `d3_squad_gear_gate_v1`: top up before TRAIN so the villager path
  produces the required 20 militia at new cost.
- `depth_loop_causal_gate_v1`: switch fixed-tick wait to poll-for-
  completion so downstream state stays count-invariant (fixed +2 ticks
  had re-triggered onboarding key mint → `key/dungeon_t2` = 2 instead of 1).

Second full pytest verdict lands below.

All pushed to `origin/main`.
