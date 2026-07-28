# AURION — PROGRESSION INTEGRITY (durable findings)

> **Covers:** numeric/structural contradictions BETWEEN systems — where one system demands
> something another system cannot deliver. These are not bugs in a handler; they are design
> holes that only appear when you measure two systems against each other.
> Kept here because they must survive sessions. Verified findings carry file:line.
> Companion to `GAME_CONTRACT.md` (what the game must do) — this file records where it can't.

_Last updated: 2026-07-20 (P1 re-established, P9 added; earlier dungeon tables INVALID)_

## Verified holes (measured, with citations)

### P1 — RE-ESTABLISHED. Both earlier calibration tables in this file were invalid.
> **Read this before trusting any dungeon number.** P1 was written correctly, then I
> "corrected" it to "room 1 already works", and that correction was an artefact of a
> bypassed cap. Both of my calibration tables measured a party of 13-16 units against a
> cap of 8. They are deleted, not amended — do not build on them.

**Why they were invalid.** `EQUIP_VILLAGERS` gear does not upgrade the units you send;
`battle_v1` merges gear-derived units INTO the stack
(`squad_combat_v1.normalize_stack(troops, militia_gear, units)`, battle_v1.py:327-339):

    send {militia: 8}, gear 0 -> fights {militia: 8}               =  8
    send {militia: 8}, gear 5 -> fights {militia: 8, spear_t1: 5}  = 13
    send {militia: 8}, gear 8 -> fights {militia: 8, spear_t1: 8}  = 16

The cap counted the payload, so "8 geared" fought as 16. Closed 2026-07-20: the cap now
counts the normalised party, with a guard that pins it.

**Re-measured honestly (8 units total, unchanged formula, choice=hold):**

| party | units | attack / defense | room 1 |
|---|---|---|---|
| 8 bare militia | 8 | 16 / 8 | FAILED |
| 5 geared + 3 bare (what the corridor gives) | 8 | 11 / 8 | FAILED |
| 8 geared + 1 bare (max gear) | 9 | 10 / 9 | FAILED |

So the original finding stands: **tier 1 / room 1 (9 militia + 4 archers = 13 defenders)
is not winnable by any honest 8-unit party.** And gear currently makes it *worse* — see P9.

**Gear-value calibration (1 militia + 7 geared = 8 units, room 1, hold):**

| spear_t1 atk/def | party attack / defense | room 1 |
|---|---|---|
| 1/1 (today) | 9 / 8 | FAILED |
| 2/1 (= militia) | 16 / 8 | FAILED |
| 2/2 | 16 / 15 | FAILED |
| 3/2 | 23 / 15 | FAILED |
| 3/3 | 23 / 22 | FAILED |
| 4/3 | 30 / 22 | FAILED |

Even at nearly double a bare party's attack, room 1 holds. **Gear value alone cannot fix
this** — the cap, the gear value, and the room formula are three numbers that must be set
together. Owner decision reserved; nothing changed.

### P9 — Gear is a DOWNGRADE per slot (the most serious finding in this file)
- Hardcoded base units (`squad_combat_v1.py:26-30`): `militia 2 atk / 1 def`,
  `archer 3/1`, `scout 1/1` — plain integers.
- Content units (`game/content/units/units_v1.json`) are authored in *milli* on a
  different baseline: `spear_t1` is `attack 900, defense 1250`, and
  `unit_battle_stats` converts with `(milli + 500) // 1000` → **1 atk / 1 def**.
- So a geared slot has **half the attack of a bare militia**, and the two scales never
  agreed: content is written against a baseline of 1.0, the hardcoded units against 2.0.
- Consequence: under an honest cap, replacing militia with geared units makes the party
  weaker (measured: 16/8 bare → 11/8 with 5 gear → 10/9 with 8 gear).
- **GAME_CONTRACT article 7 promises "dungeon → gear → visibly stronger in combat". The
  game currently delivers the opposite.** Gear only ever helped by adding bodies past a
  cap that was not being enforced — which is exactly how P1 got mis-measured twice.
- This is one number in content, not a rescale. But it must be set together with the room
  formula (see the calibration above), so it is owner-gated too.

#### P9 progress (2026-07-20, step 1 of the owner's order — DONE) and a deeper measurement
- **Single source of truth shipped:** militia/archer/scout are now declared in
  `units_v1.json` in milli (2000/1000 hp10, 3000/1000 hp8, 1000/1000 hp6 — byte-identical
  to their old hardcoded values, pinned by `test_contract_unit_stats_single_source_v1`).
  `BASE_UNIT_STATS` is documented as the fail-closed fallback only and must stay equal to
  content. `army_mission_v1` (which read the fallback directly) now reads the same source
  as battle. No number changed anywhere — this slice moves the source, goldens prove it.
- **The deeper hole, measured:** the battle conversion `(milli + 500) // 1000` does not
  just misalign militia vs content — it CRUSHES the content family's own ladder:

      spear  t1 900 → 1   t2 1050 → 1   t3 1250 → 1     (three tiers, one number)
      sword  t1 1100 → 1  t2 1350 → 1   t3 1700 → 2
      archer_t1 1050 → 1  t2 1300 → 1   t3 1650 → 2

  The content is authored at 5-15% granularity; the battle integer scale has ~100%
  granularity at these magnitudes. **No global multiplier fixes this** — at ×2 or ×2.5,
  t1 and t2 still collapse to the same integer. Fixing the P9 inversion properly means
  choosing a battle-stat resolution (e.g. battle math in milli, or integer stats one
  order of magnitude larger), which changes every report number and golden baseline —
  an owner decision that belongs to the transplant (step 2), not to this slice.
- Also note for the transplant: `alpha/dungeons.py:_party_power` is a THIRD scale
  (militia=1, archer=2, hero level ×2, equip_bonus flat). The transplant must pick ONE.

#### P9 RESOLVED in the engine (2026-07-20, owner decision: option a — milli battle math)
- Battles resolve in milli — the fixed-point currency the engine already used for loot
  multipliers and basis points. `combat.milli_stats_enabled` defaults ON (deliberate);
  the flag is a reversibility valve with a proven escape test.
- ONE power currency now exists: unit stats (authored milli), hero contribution
  (`hero_damage_milli_per_level`), and equip bonus (gear `mult_milli`) all compose in
  milli. The third scale (`alpha _party_power`) dies with the alpha path retirement.
- The authored tier ladder survives: spear t1 900 < t2 1050 < t3 1250 stay DISTINCT
  (the integer scale collapsed all three to 1).
- Display stays human-scale at two declared boundaries: the squad snapshot block
  (reports/UI preview, integer stats) and `_OUT` on persisted damage amounts. The player
  never sees "attack 24000".
- Verified: 19/19 goldens green with ZERO golden bytes changed (baseline worlds contain
  no battles — nothing to regenerate, reported rather than assumed); corridor passes all
  13 quests under milli incl. t2_npc_win; combat clusters 457/0; parity family (preview
  == report, identical-worlds replay) passes with UNCHANGED assertions; dev lane 1221;
  RC gate x2 verdict-identical.
- What P9 still needs: the gear VALUE calibration (step 4) — spear_t1 at authored 900
  atk is still below militia 2000 per slot; now it is finally measurable at full
  resolution instead of being rounded into a lie.
- **Step 4 DONE (2026-07-20), measured both sides on the real milli engine:**
  - `spear_t1` **2200/2800** — strictly beats a militia slot (2000/1000) in both stats.
  - Tier-1 rooms **(6m,2a) / (7m,2a) / (8m,2a)**; formula `militia = 3+2t+r`,
    `archer = 1+t` is now the SINGLE authority — the old formula × content-template
    multipliers (×1.2/×1.5) double-applied pacing into rooms no legal party could beat.
  - `hero_xp_per_room_base` **100**: within-run growth carries the boss (L1 takes r1,
    L2 takes r2, L3 takes the boss) — the transplanted hero model is the mechanism, as
    designed. Measured control: at base 50 the boss needs a SECOND run (fail-then-learn);
    100 gives the single-pass tutorial clear.
  - Laws pinned on real content (`test_contract_art7_calibration_v1`): bare-8 fails r1 ·
    corridor party (3 militia + 5 expedition spears) clears all three in one pass ·
    the clear mints hero gear · hero ends at exactly 300 XP.
  - Impact wave: 12 stale pins/scenarios adapted, each with the reason in-line; the most
    valuable find — kill counts and damage SUMS are non-monotone under milli (a boosted
    attacker routs the defender earlier: fewer dead, shorter fight). The honest monotone
    observable for "gear makes you stronger" is the FIRST STRIKE (pinned).
- **KNOWN INCOHERENCE for the owner's family pass (deliberate, documented in the milli
  pin):** only spear_t1 was calibrated (first-hour scope). spear_t2 (1050) and spear_t3
  (1250) now sit BELOW t1 — unreachable in the first hour, but the family-wide content
  pass must restore t1 < t2 < t3 on the militia-2000 baseline, and resolve the
  identity-low-attack units (rams) the "worse in none" rule deliberately does not cover.

## P10 — TWO DUNGEON IMPLEMENTATIONS. This supersedes every other dungeon item.

**Everything measured in this file was measured against the replacement system, not the
designed one.** Both are live, wired to different commands, in the same dispatcher:

    tick_runner.py:73  from game.alpha.dungeons import apply_dungeon_enter, apply_dungeon_choose
    tick_runner.py:74  from game.mvp.dungeon_raid import apply_dungeon_raid

| | `game/alpha/dungeons.py` (designed) | `game/mvp/dungeon_raid.py` (measured) |
|---|---|---|
| commands | `DUNGEON_ENTER` (:10315), `DUNGEON_CHOOSE` (:10442) | `DUNGEON_RAID` (:10472) |
| party power | `_party_power(squad, hero_level, equip_bonus)` (:384) — `militia*1 + archer*2 + (lvl-1)*2 + equip_bonus` | flat per-unit stats, **no hero term at all** |
| hero | levels from XP (:776-782), fatigue + wounds as a risk sink | absent |
| progression gate | tier ≥ 2 requires `hero_level >= 2 OR equip_bonus > 0` (:516-527), else `DUNGEON_TIER_LOCKED` | none — every tier open |
| squad cap | none in this path | hardcoded 8 (now config) |

**The designed model already contains the progression loop this file kept proposing:**
hero levels and equipment are what unlock deeper tiers, and gear is *additive to party
power* rather than a separate weak unit. P9's "gear is a downgrade" does not exist here —
`equip_bonus` is added, not substituted.

**Why the player never reaches it — stated in the client, verbatim
(`aurion_web/js/combat.js:1394-1400`):**

> the march-based DUNGEON_ENTER flow has NO continuation UI — after arrival the run waits
> for DUNGEON_CHOOSE steps that no client surface offers (0 references in aurion_web/js).
> Entering it silently locks the squad (+key) into a run that never produces a report,
> gear, or a returning march. Route every dungeon entry to the combat-based DUNGEON_RAID
> modal instead.

So the UI **intercepts** the flow's own `dungeon_enter` action (`/quick/dungeon_enter`,
which the server turns into `DUNGEON_ENTER`) and re-routes it to `DUNGEON_RAID`
(combat.js:1399-1419, `choice` hardcoded to `"hold"`). A 2026-07-16 audit did this to fix
a real dead end — but the effect is that **the owner's dungeon design has been unreachable
ever since, and every number tuned since then was tuned on its replacement.**

**Owner decision + transplant status (2026-07-20):** neither implementation survives
whole — the brain moves, the player does not. `dungeon_hero_model_v1.py` now holds the
transplanted rules and BOTH doors read it:

  - command capacity: `squad_cap` is the L1 value (+`squad_cap_per_level` per hero level
    when `hero_model_enabled`); enforced on the LIVE `DUNGEON_RAID` path, which had **no
    cap at all** before (measured — "small elite party" existed only on the alpha path
    the client bypasses), and on `DUNGEON_ENTER` via the same helper;
  - availability outranks capacity (asking for troops you do not own still answers
    `not_enough_troops`);
  - hero damage rides the same milli-multiplier channel as hero gear (alpha `_party_power`
    pattern; L1/off composes exactly 1000 — byte-identical);
  - tier >= 2 locks behind `hero_level >= 2 OR equipment`, checked BEFORE key consumption;
  - a won room credits `base * tier` XP exactly once per applied command (ledger dedup,
    duplicate-application test);
  - `hero_model_enabled` defaults OFF; the base cap is NOT behind the flag (standing
    decision). Legacy mass-party dungeon pins opt out explicitly via `squad_cap` config
    with a stated reason — their subject is keys/gear/determinism, not party size.

Still deliberately NOT done: room recalibration (step 3 — needs the resolution decision
from the P9 addendum), fatigue/wounds as a risk sink (alpha :780-782, considered, deferred),
and the deliberate retirement of the alpha dungeon path (step 4).

**Consequence for P1 / P9:** do not tune `dungeon_raid.py`'s room formula or `spear_t1`'s
stats until this is decided. Either the designed model gets its missing continuation UI
(`DUNGEON_CHOOSE` has zero client references) and becomes the live path, or it is retired
deliberately and its hero/tier/XP design is ported into the replacement. Tuning numbers
first would harden the accident.

### P2 — The gear branch sits entirely behind that unwinnable gate
- Hero gear drops **only** from `dungeon_raid.resolve_hero_gear_drop`. No other source exists.
- `t2_salvage_hero_gear` and `t2_craft_from_shards` consume hero gear → both are unreachable
  while P1 stands. Circular: you need gear to clear the dungeon, gear only comes from the dungeon.
- Consequence: **GAME_CONTRACT article 7 (dungeon → gear → visibly stronger in combat) is not
  playable at all today** — and it is the stated differentiator vs. a plain Travian-like.

### P3 — Two dungeon entry paths count units differently
- `DUNGEON_ENTER` cap counts **only** `militia` + `archer` (`tick_runner.py:10247-10248`).
- `DUNGEON_RAID` accepts arbitrary unit keys in `troops` (`dungeon_raid.py:619-635`).
- So geared/role units are uncapped on one path and absent from the other's accounting.

### P4 — Dungeon runs are disabled by default
- `world_config.py:143` `"run_enabled": False` ("default off for baseline stability").
- Even with P1-P3 fixed, fresh worlds cannot run a dungeon until this is enabled
  **per world profile** (never the global baseline — goldens depend on it).

### P5 — Guided chain never routes the player to a dungeon
- `map_guidance.py:126-127`: a dungeon target requires an already-scanned dungeon POI.
  With a key in hand and no scan, guidance falls through to "explore nearest unexplored".
- The corridor therefore needs an explicit "scout the dungeon" + "travel there" step before
  any quest that demands spending a key. (`DUNGEON_ENTER` also requires the hero to be
  physically on the tile — `travel_required_not_at_location`.)

### P6 — The corridor's market steps need a building the corridor never asks for
- `market.py:64-78` `_assert_player_has_marketplace`: creating OR accepting a trade needs
  `village.buildings.market >= 1` ("Build a Marketplace to trade"). It is a progression
  gate, explicitly not the ops kill-switch.
- The live chain builds **farm, barracks, workshop** — measured:
  `[q['id'] for q in quests if 'build' in q['id']] -> ['t2_build_farm', 't2_build_barracks',
  't2_build_workshop']`. No marketplace step exists anywhere in it.
- So `t2_create_market_offer` and `t2_accept_market_offer` are both unreachable. Measured
  live (2026-07-20): the rail offered `market_create_suggested`, the autoplayer fired it
  **306 times**, and `market.json` was never created in the workdir — every call failed the
  gate. The quest sat at have=0.
- Same class as P2/P5: a chain demanding a resource whose source sits outside it.
- **Resolved 2026-07-20.** The standing task "CONTRACT-13: marketplace unbuildable on fresh
  world" is STALE — measured on a fresh world:
  `VILLAGE_BUILD_START {village_id, building: "market"} -> buildings.market = 1`.
  (The legacy `BUILD` command is disabled — "BUILD legacy command disabled; use
  VILLAGE_BUILD_START" — which is likely what the old task actually hit.)
  So this was a missing chain step, not a bug. Added `t2_build_market` before both trade
  quests, with copy in ui_labels + en.js + cs.js, and `market` added to the flow's
  `_KNOWN_BUILDINGS` so the generic `t2_build_*` branch can actually drive it — without
  that the new step was offered as `guide_market` (no api) and stalled, i.e. a dead step.
- **Naming smell, not yet a hole:** `VILLAGE_BUILD_START` accepted BOTH `"market"` and
  `"marketplace"` and produced two separate buildings (`{market: 1, marketplace: 1}`). The
  trade gate reads `market`. Unverified whether `marketplace` is reachable from the UI; if it
  is, a player can build the wrong one and stay gated. Worth one measurement.

### P7 — NPC camps under-provision the quest, but do NOT lock the player out
- Answering the open question "is the raid gate the same class as P1?" — **no**, and the
  reason is the cap.
- Tier-1 camps hold 5-6 militia (`game/content/npc/npc_camps_v1.json`, `refill_troops`),
  while `t2_train_militia` only asks for **3**. So the quest under-provisions its own fight.
- It is not a lockout because raids have **no squad cap**: the 8-unit limit lives only in
  the `DUNGEON_ENTER` branch (`tick_runner.py:10245-10258`, counting militia+archer). The
  player simply trains more and out-scales.
- Measured live: entered `t2_npc_win` with `{militia: 3, scout: 1}`, won with
  `{militia: 7, scout: 1}` — 4 steps, winner ATTACKER vs `npc_0`.
- **This is the sharpest statement of P1**: identical numeric mismatch, opposite outcome,
  purely because one path is capped and the other is not. Any dungeon rescale must make the
  capped squad able to do what the uncapped one can.


### P8 — `VILLAGE_BUILD_START` accepts any string as a building
- Measured: `VILLAGE_BUILD_START {building: "totally_not_a_building"}` produced
  `buildings["totally_not_a_building"] = 1`. There is no whitelist.
- It also accepts BOTH `"market"` and `"marketplace"` and creates two distinct buildings,
  while the trade gate (`market.py:64-78`) reads only `market`.
- **Not a player trap today:** `aurion_web/js/village.js` only ever sends `"market"`, and
  `_quick_build_id` (`player_flow_v1.py:82-85`) passes ids through unchanged except
  `farm -> crop_field`. So the UI cannot reach the wrong one.
- It stays a real hole for any other client, a bot, or a future UI edit: a typo mints a
  phantom building and (apparently) spends resources for nothing. Severity: low today,
  trivial to fix with a whitelist, dangerous the day someone adds a building picker.

#### Tactical choices measured — they work, and they are not enough
My calibration above sent `choice: "breach"` on every raid — the ×1.2 losses option
(`dungeon_raid.py:513-527`: breach ×1.2 losses, hold ×0.8, gamble ×1.5). That was grinding
the party down on purpose. Re-measured on TODAY'S UNCHANGED formula, 8 geared:

| strategy | result |
|---|---|
| breach ×3 | r1 clear, **r2 fails** |
| hold ×3 | r1 clear, **r2 fails** |
| hold/hold/gamble | r1 clear, **r2 fails** |
| hold/hold/breach | r1 clear, **r2 fails** |
| hold ×3, 8 BARE (control) | **r1 fails** — gear still decides room 1 |

The choices are NOT decorative — room-1 losses scale exactly as the multipliers say:
`hold 3 · breach 4 · gamble 6` militia lost, and gamble kills more defenders (7 vs 3-4).
But the best available play still cannot take room 2.

**The detail that points at the fix:** `spear_t1` units take **zero** losses in every run —
only the bare militia die. The party that reaches room 2 is `5 militia + 8 spear_t1`
(after hold). Attrition falls entirely on the ungeared half, so "bring more gear" is
already the game's own answer — it just runs out because the squad cap is 8 and only 8
pieces of gear were available. That is the thread to pull, not the room's size.

**Verdict:** a real hole — rising rooms with no attrition counterweight that a capped party
can actually apply. Per owner direction the fix keeps the rising pacing and adds the
counterweight instead: (a) hero contribution to the squad (existing system, fits "small
elite party", and creates the progression loop hero gear → deeper dungeons), then
(b) partial regeneration between rooms. Making room 2 weaker than room 1 is rejected —
it fights the symptom and breaks the stated pacing.


## The write↔read map (the root of P1-P8)

Every wall found today had one shape: **the action writes to one store, the condition reads
another.** This is the full map, so the next one is found by reading, not by hitting it.

Method: for each live quest, the store its `complete_when` READS; for the flow action that is
supposed to satisfy it, the store that action WRITES. Mismatch = hole.

| # | Quest | Condition reads | Driving action writes | Match |
|---|---|---|---|---|
| 1 | t2_found_village | `villages.json` (owned village exists) | REGISTER → `villages.json` | OK |
| 2 | t2_build_farm | `village.buildings` | `quick/build` → `village.buildings` | OK |
| 3 | t2_build_barracks | `village.buildings` | `quick/build` → `village.buildings` | OK |
| 4 | t2_train_militia | `village.troops` | `quick/train` → `village.troops` | OK |
| 5 | t2_train_scout | `village.troops` | `quick/train` → `village.troops` | OK |
| 6 | t2_scout_target | **`events.jsonl`** (SCOUT_REPORT events, `quests_v1.py:428-435`) | `quick/scout` → scout job → event | OK, but the only condition reading the event log |
| 7 | t2_npc_win | **`player_stats.json`** (`stats.npc_tier1_wins`, `quests_v1.py:1077`) | `quick/scout`+raid → battle → stats | OK |
| 8 | t2_threat_noticed | **`world.json`** `threat.by_player` | raid side effect → world threat | OK |
| 9 | t2_build_workshop | `village.buildings` | `quick/build` → `village.buildings` | OK |
| 10 | t2_dd_expedition | `expeditions.json` items **+ world.stats** | EXPEDITION_SEND/START/CHOOSE → `expeditions.json` | **WAS A HOLE — fixed cbeaeec** (counted only the `node_id` shape; `world.stats.dd_expeditions_completed_total` is read in 4 places and written in 0) |
| 11 | t2_arm_villager | `village.militia_gear` (`quests_v1.py:340-347`) | EQUIP_VILLAGERS → `village.militia_gear` | **WAS A HOLE — fixed 7300b73** (the action first sent EQUIP_GEAR, which writes the hero stash, a different store) |
| 12 | t2_research | `village.research_done` **+ legacy `research.json`** | RESEARCH_START `{tech_id}` → **legacy player-scoped store** | **WAS A HOLE — fixed a12a338** (village-scoped read vs player-scoped write) |
| 13 | t2_build_market | `village.buildings.market` | `quick/build?building=market` → `village.buildings` | OK (step itself was missing — P6) |
| 14 | t2_create_market_offer | `market.json` `offers[].creator_id` | `quick/market_create_suggested` → `market.create_offer` | **UNVERIFIED** — the marketplace gate fired first, so the store was never exercised. Verify the file it writes IS `market.json`. |
| 15 | t2_accept_market_offer | `market.json` `offers[].taken_by` + `status == TAKEN` | `quick/market_accept_npc` | **UNVERIFIED** — same reason |

Flow actions with no quest that reads them (not holes, but unpaired — nothing verifies them):
`claim_tile` (CLAIM_TILE), `dungeon_enter`, `salvage_item`, `craft_shards`, `expedition_choose`,
`awaken_commander` (HERO_CREATE). The dungeon/salvage/craft three are the quests deferred with
the dungeon block; when article 7 comes back, re-run this map for them FIRST.

Guidance-only entries (`api: None` — deliberately not drivable): `guide_dungeon`, `guide_market`,
`guide_craft`, `guide_attack`, `guide_<tab>`, `wait`. These are safe by design, but note that
three of today's walls presented exactly as "a guide_* is offered and nothing advances" — a
`guide_*` on an ACTIVE quest is the symptom of this class, and worth an automated check.

**Score: 3 of 15 conditions were broken this way, 2 more are unverified.** All three broken ones
were invisible in code review and only appeared when the two stores were compared with real data.

## P11 — The parallel-implementation map (the root under everything in this file)

Every hole in this document is a symptom of the same structural fact: **`game/alpha/` and
`game/mvp/` are two generations of the same game model, and both are live in the same
dispatcher.** Nothing is behind a feature flag; they are wired to different commands, or
to different payload shapes of the SAME command, and which one a player reaches depends on
what the client happens to send.

All four alpha modules are imported by production code (verified by import search):

| domain | designed (`game/alpha/`) | replacement (`game/mvp/`) | how they split | recorded as |
|---|---|---|---|---|
| dungeon | `dungeons.py` — `DUNGEON_ENTER`, `DUNGEON_CHOOSE` (tick_runner:73) | `dungeon_raid.py` — `DUNGEON_RAID` (tick_runner:74) | different commands; the **client re-routes** the flow's own dungeon_enter to DUNGEON_RAID (combat.js:1394-1419) | **P10** |
| expedition | `expeditions.py` — `apply_expedition_send/start/choose` (tick_runner:68-72) | `expedition_dd_v1.py` — `dd_start_run`, `dd_apply_choice` (tick_runner:8077, 8316) | SAME command `EXPEDITION_START`, routed by payload shape: `dd_mode` → dd, `expedition_id` → alpha, `x/y` → a third "session" schema (tick_runner:8066-8090) | the quest counted the dd store while the Hall drives the alpha one — fixed cbeaeec |
| research | `research.py` — player-scoped store, `apply_research_start` (tick_runner:75) | village-scoped `research_state_v1` in the village doc | SAME command `RESEARCH_START`, routed by whether `village_id` is present; the UI omits it, so the UI writes the player store | write/read split — fixed a12a338 |
| hero | `heroes.py` — create/equip/perks/spells/fatigue (tick_runner:55-62), plus `_party_power(hero_level, equip_bonus)` in `dungeons.py` | no replacement; `dungeon_raid.py` simply has **no hero term** | the hero model exists and is live for its own commands, but the dungeon the player actually plays ignores it | **P10** |

Also found: `game/mvp/dungeon.py` exists with **no production importer** — a third dungeon
module, apparently dead. Not deleted, not verified; flagged only.

**Why this matters more than any single number.** Three separate holes fixed today
(`t2_dd_expedition`, `t2_research`, and the P9 gear inversion) were all the same shape: a
quest condition or a UI action bound to one generation while the other generation was the
one doing the work. Tuning numbers inside `mvp/` hardens whichever generation the client
happens to hit today. The decision this file needs first is not a formula — it is, per
domain: **which generation is the product?** Then port or retire the other one deliberately.

Nothing here was changed. This is a map, not a fix.


## Open questions (not yet measured — do NOT assume)

- **Is 8 the right squad cap at all?** It is a hardcoded monolith constant with no stated
  rationale. It must be justified against: dungeon room formula, NPC camp strength, the
  villager/gear economy, and what the corridor can actually field by that point.
- Are there other quest conditions that read a surface no player action writes?
  (Two were already found: `DD_EXPEDITION_COMPLETED` counted a store nothing wrote;
  `GEAR_EQUIPPED` counts `village.militia_gear`, not hero stash.)
- ~~Do NPC camp strengths scale coherently…~~ **Answered: P7.** Same mismatch, no lockout,
  because raids are uncapped.
- ~~Does any other content chain demand a resource whose only source sits later…~~
  **Answered: P6** (marketplace building) in addition to P2 (hero gear).
- Does the market chain work at all once a Marketplace exists? Not measured — P6 was found
  at the gate, so everything behind it is still unverified.
- `MARKET_CREATED`/`MARKET_ACCEPTED` read `market.json` offers (`quests_v1.py:132-146,1067`).
  Whether the create path writes that same file is UNVERIFIED — the gate fired first, so the
  store was never exercised. Check before assuming the counting is sound.

## P12 — the intel chain to the dungeon was dead end-to-end (found 2026-07-20, fixed)

Three independent breaks, each alone fatal to article 7's "scan the dungeon, then enter":

1. **No player-reachable SCAN surface.** `scanned_tiles` is written ONLY by the
   `SCAN_AREA` command (tick_runner:9992), and the only live sender was the one-shot
   spawn scan (radius 5). The nearest dungeon (seed 1: (6,0), distance 6) sits outside
   it. `/quick/scout` is `SCOUT_SEND` — village espionage; its report never scans the
   tile. Fixed: new `/api/game/quick/scan` -> `SCAN_AREA {x,y,radius:2}` (mirrors the
   tile CTA the API already advertised), and the guided rail's scan action posts there.
2. **map_guidance could not read the engine's tile format.** The engine stores
   seen/scanned tiles as `"x,y"` strings; `map_guidance._parse_xy` accepted only
   `{"x":..,"y":..}` dicts, so against every REAL world guidance saw ZERO scanned
   tiles — the whole "scanned dungeon" priority was dead code since it was written.
   Its sibling tests passed because they feed dict-shaped stores the engine never
   writes (named mistake 13). Fixed + pinned on the stored format
   (test_map_guidance_reads_engine_string_tile_format_v1; failing-first: red).
3. **The designed t1-key source ran only inside a gate's synthetic world.** The
   onboarding reward machine (`ux_rewards_v1`, step_first_expedition ->
   {bp/unit_spear_t1, key/dungeon_t1} exactly once, pinned by
   depth_loop_causal_gate_v1) is gated on a workdir `ux_config.json` that only that
   gate ever wrote. Players never got the t1 key; the tutorial keyrun expedition
   grants key/dungeon_t2 deliberately (gate-encoded: t2 key targets a t2 dungeon —
   an earlier attempt to "fix" it to t1 was reverted on reading the gate). And with
   `pve.require_dungeon_key` defaulting False, no key was ever BURNED, so the
   t2_spend_dungeon_key quest (KEYS_SPENT >= 1) was unsatisfiable in the played
   world. Fixed profile-only (serve_and_smoke + autoplayer, never baseline):
   `require_dungeon_key=true` + `ux_config.json` enabling the reward machine.

Corollary fixed the same day: the guided rail arms owned unitgear before the dungeon
door (player_flow dungeon branch) — the calibrated rooms assume a capacity-filled
geared party, and the quest chain only teaches equipping ONE villager.

## P13 — the craft quest walls the rail behind a 12-run grind (found 2026-07-20, OWNER DECISION)

With the whole dungeon loop finally live, the corridor advanced 13 quests and
measured the wall: `t2_craft_from_shards` (HERO_SHARD_RECIPE_CRAFTED >= 1) needs
shards the gear law prices at 10x uncommon_shard (common craft) / 12x rare_shard
(uncommon craft), while ONE full dungeon clear + salvage yields 1-2 shards
(salvage:recipe = 2:10 / 1:12 — measured via gear_law hero_salvage_yield_* and
hero_shard_recipe_required). First-hour reality: the craft quest sits ~10 clears
away, and because the rail is sequential, every quest behind it (research,
market, ...) is walled too. The article-7 ACCEPTANCE (gear drops -> equip ->
measurably stronger) does NOT need the craft, so it is unaffected.

Owner options (deliberately NOT decided by the agent — economy contract):
  a) cheapen the first craft (recipe cost or a first-craft discount),
  b) raise early salvage yields,
  c) move t2_craft_from_shards later in the chain (it stops walling
     research/market but stays a long-horizon goal),
  d) change the quest condition to something first-hour-satisfiable.

Fixed the mechanical half the same day: the craft SUGGESTION used to fire at
>= 1 shard, so the guided rail pushed an always-rejected primary CTA
(shard_recipe_missing_shards x289 in one corridor run). It now gates on the
gear-law price (test_first_loot_salvage_flow_v1 pins both directions).

## P14 — the click path wedges on quest regression + a claim that never lands (found 2026-07-21, OPEN)

The article-7 CLICK acceptance (tools/art7_click_acceptance_v1.py — a real
Chromium clicking only player-visible controls) cannot get past the first-hour
combat stretch. Three independent runs (1200 clicks / ~3000 ticks each) wedge
identically:

1. **TROOP_COUNT quests regress.** When militia die in the NPC fights the rail
   RE-ACTIVATES t2_train_militia, while the already-completed later quests
   (train_scout, scout_target, npc_win) pile up in `claimable`. CONTRACT-8
   territory (quest conditions revert) — the corridor autoplayer never shows it
   because it trains constantly and claims via the API.
2. **The taskmaster claim never lands from a click.** With 3 quests claimable
   for thousands of ticks, repeated clicks on the claim surfaces leave
   `claimable` unchanged. Engine-side the claim is VALID (probe: quests done,
   unclaimed, CLAIM_REWARD write accepted). Candidate: the claim CTA renders
   somewhere the primary-button walker never reaches, or the click drops
   silently (std. 2). Needs a focused browser repro.
3. Also fixed along the way, in the driver: `inspector-quest-claim` claims the
   ACTIVE quest id — during a regression that quest is incomplete, so that
   button 400s (quest_not_complete) forever; and the battle replay modal
   auto-opens over the whole board after every fight and must be closed.

Status: acceptance A-D NOT yet green by click. The engine-level loop is proven
(corridor 13 quests, a634f02); the acceptance tool + evidence screenshots
(reports/ui_review/art7_acceptance/) are committed for replay.

CORRECTION (2026-07-21 morning, synthetic repro): **finding 2 is WITHDRAWN —
the claim mechanism works.** A fresh world with an engine-forced regression
(militia 1, three quests done-unclaimed) rendered the taskmaster claim link
visible, and three clicks produced three 200s on /quests/claim (found_village,
build_farm, build_barracks claimed; the claimable list shrank accordingly).
The v6-v10 acceptance wedge was DRIVER-inflicted: the driver's anti-stall
rotation never reset its stuck counter, so after the first stall it perpetually
clicked one ineffective rail button while the claim link sat visible in the DOM
(instrumented trace: 1150 consecutive rotation picks with dockClaim=true).
Finding 1 (TROOP_COUNT quests regress when militia die) stands as a REAL
product behavior, but it does not wedge a human — the claim link and the train
CTA both remain reachable; it costs re-training, not progress. What remains
open is only: a human (or a competent driver) walking the A-D path end to end.

## P15 — NPC first-blood camp scales with WORLD age, so a new player is dead on arrival (found 2026-07-21, OWNER DECISION)

Measured on the owner's aged world (tick 12279) vs a fresh one (tick 100): the
SAME first-blood tutorial camp `npc_village_0` (owner `npc_0`) held **5 militia
fresh** and **50 militia + 1 archer aged**. A new player spawns with 2 militia,
so the tutorial's own first-battle target (quest `q5_win_battle_npc_village_0`)
is unwinnable, and the tile banner asks for ~75 militia — a wall no fresh player
can climb.

Mechanism (tick_runner.py:13606-13628, "NPC progression P34.2"): every 50 ticks
`npc_village_0` gains +1 militia (cap 50); every 200 ticks it builds wall lvl1.
The drip is keyed to the **absolute world tick**, so the camp reaches its cap
(50) after ~2500 ticks and stays there. The cap exists — but it is a WORLD-age
cap, and `npc_village_0` is EVERY new player's tutorial target regardless of when
they join. Join a world that's been ticking for an hour and first-blood is a
maxed fortress.

Proposal (balance/feel — the owner decides, NOT implemented here):
  1. **Scale to player age, not world age (owner's steer).** The first-blood
     camp a given player is routed to should present strength scaled to THAT
     player's tenure (ticks since their REGISTER), not the world tick. Because
     `npc_village_0` is one shared object with one troop count, the clean shapes
     are: (a) freeze `npc_village_0` at a fixed first-blood strength (~5) and
     never grow it — it is the tutorial camp, not a veteran target; move
     world-age escalation onto the farther tier-2+ camps a new player isn't
     routed to; or (b) keep a shared camp but derive the per-player recommended
     force / "outmatched" banner AND the matchmaking from the viewer's tenure so
     new players are never pointed at a camp they can't beat.
  2. **Lower the first-blood cap.** If a single global camp is kept, cap
     `npc_village_0` growth at a first-blood-appropriate level (~6-8) so it stays
     beatable from a 2-militia start, and let the escalation live on higher-tier
     camps.
Option (1a) is the smallest change that matches the owner's "scale to player age,
not world age" and keeps the tutorial always winnable. Left for the owner because
it is a balance/pacing call, and because "how hard should first blood feel" is
his to judge.

## Method that finds these

Reading one system never reveals them. They only appear when you take a requirement
(quest condition, gate, cap) and trace it to the system that must satisfy it, then compare
the two with real numbers. Every hole above was found that way; none was visible in review.

## P16 — a UI surface with no reachable player path (found 2026-07-21, FLAGGED)

Same shape as **P11**, one floor up: not two engine generations, but **two tile-detail
renderers in `aurion_web/js/world.js`, only one of which the current shell ever shows.**

- `mapTileModalHtml` (world.js:747) builds the tile **sheet** the Travian shell's selection
  FSM renders (`selectTile` → `MapSelectionFSM.select` → sheet). This is what a player sees
  when they tap a tile.
- `sidePanel` (world.js:929) builds a parallel tile-detail panel — including an NPC/enemy
  **raid card** (world.js:1020: "your militia" line + `renderRaidChoiceButtons` safe/full/
  greedy). But that card only renders into `#mapSide`, and `#mapSide` is populated **only in
  the non-Travian legacy shell** (`selectTile` line ~1136 gates it behind `!isTravianShell()`).
  In the Travian shell — the only shell the product ships — the NPC raid card in `sidePanel`
  is never mounted.

Why it matters: during A3 (raid CTA reading the squad pick instead of the home garrison) I
"fixed" the militia source on **both** the sheet path (line 805, live) **and** this
`sidePanel` NPC card (line 1020). Only the first is reachable; the second is maintenance on a
surface no click reaches. That is green on the wrong boundary — the same trap as verifying A4
by calling `renderSquadWorkshop()` directly while the Army tab is soft-locked. The `army.js:794`
raid-choice IS reachable (Army target-hunt), so the A3 fix still lands where it counts.

Decision: **do not delete `sidePanel`** (the legacy shell and its tests still reference it), but
stop investing in its raid card. Either mount it in the Travian shell (make it reachable) or
retire the Travian/`#mapSide` split deliberately — same "which surface is the product?" question
P11 asks of the engine, asked here of the UI. Not changed; flagged.

## P17 — reload can drop a player onto the shared launcher guest (found 2026-07-21, OWNER DECISION)

The game's identity is entirely client-driven: the server's `_resolve_player_id`
(service.py:4051) reads the `player_id` the client sends (dev/no-auth mode), which
comes from `SKEY` (`aurion.play.session.v1`) restored at boot. That part is stable —
a returning player with a valid session reloads onto the same guest + village
(verified live: guest_00001/v_001 survived a hard reload).

The hole is the re-mint fallback. `boot()` (shell.js:324) does:
```
if(s && s.player_id){ S.sess=s; try{ await apiGet("/api/game/me"); }catch(_e){ S.sess=null; } }
```
Any `/api/game/me` failure — most importantly a **server restart**, which invalidates
the session token — nulls the stored session. `boot()` then calls
`startFreshSession()` → `POST /api/game/beta/start` with an empty body, and that
returns the **shared default guest (guest_00001, the launcher's health-check guest
minted at world tick 2)** rather than a unique new one. So a player who founded
guest_00002/v_002, after a restart-triggered reload, silently becomes
guest_00001/v_001 and their village is gone. This is the owner's "reload mění hráče"
and pairs with **P-CONTRACT-11** ("restart wipes world"): the world reset and the
identity fallback compound.

Two coupled decisions for the owner (both on the session-minting chokepoint in the
`service.py` monolith + `shell.js` boot — deliberately not touched here):
  1. **Should `/api/game/me` failure discard the session?** A transient failure
     (restart mid-session) should NOT silently reassign identity. Keep `S.sess` and
     retry, or distinguish "player not found" (re-found) from "server unreachable"
     (keep + retry).
  2. **Should `beta/start` with no player_id mint a UNIQUE guest** instead of
     returning the shared launcher guest? A shared default means every re-mint
     collides on guest_00001/v_001.
Client-side mitigation already shipped (8ce1672): `?fresh`/`?reset` now clears all
three identity stores together so a reset can't leave a diverging key. The re-mint
fallback itself is left for the owner — it is the identity path, highest blast
radius (a wrong change = everyone loses their village).

## P18 — SKEY (aurion.play.session.v1) rozchází se s S.sess.player_id po foundu (found 2026-07-21, OPEN SYMPTOM)

Zaznamenáno potřetí a dvakrát odbyto — teď jako otevřený symptom, nezkoumáno do hloubky.

Po `startFreshSession` (skip-intro found) je `S.sess.player_id` = nově mintnutý guest
(např. guest_00009, village v_009), ale `localStorage["aurion.play.session.v1"]` (SKEY)
v tomtéž okamžiku ještě drží starého guesta (guest_00001). `startFreshSession` (api.js:61)
SKEY zapisuje, takže rozchod je časové okno (poll app.js:64 přepisuje SKEY z S.sess na
každý refresh), NEBO write pořadí. Reload v tom okně → boot čte starého guesta ze SKEY.
Souvisí s A6 (reload mění hráče) a P17 (session recovery). Nezměřeno přesně kdy se SKEY
sesynchronizuje; kandidát: po startFreshSession zapsat SKEY synchronně a ověřit před dalším
krokem. NEOPRAVENO — jen zaznamenán vzorec, aby se přestal odbývat.

## P35 — farm/crop_field: dvě budovy, jedna má satisfikovat onboarding (found 2026-07-21, LATENT)

Rozšíření P8 (VILLAGE_BUILD_START bere libovolný string) s konkrétní obětí. `farm` a
`crop_field` jsou v `economy_costs.py:30-31` DVĚ oddělené budovy s různými costy. Onboarding
step `step_build_farm` (`onboarding_v1.json`) vyžaduje `building.crop_field ≥ 1`. Kdo
postaví `farm`, nastaví `buildings.farm` — onboarding se NIKDY nesplní, step-machine se
zasekne na step_index 1 a nikdy nedojede ke `step_first_expedition` (zdroj key/dungeon_t1) →
celý řetěz expedice→klíč→dungeon je mrtvý s „Dungeon keys held: 0".

**LATENTNÍ, ne live wedge (ověřeno grepem všech build cest):** klient i server normalizují
farm→crop_field PŘED každým postable buildem — `next_action_chip.js:107` posílá crop_field;
`village.js:767,772` (questBuildTargetId) normalizuje; server `player_flow_v1.py:321,379`
přes `_quick_build_id()` (line 85). Jediné, co poslalo raw „farm", byl TEST
test_first_expedition_grants_t1_key_exactly_once_v1 (write_command přímo, obešel normalizaci)
— opraveno commitem 46ad1c7. Quest/feed „farm" jsou jen CHECKy/labely (`buildingLevel` čte
`max(farm,crop_field)`, tolerantní).

RIZIKO: fragilní — každá NOVÁ build cesta, která zapomene normalizovat, hráče zasekne.
DOPORUČENÍ: sjednotit na `crop_field` napříč ~6 soubory NEBO normalizovat farm→crop_field
server-side v apply-build (jedno místo). ~6-souborový blok, vlastní slot ve frontě.

## P36 — tick degraduje O(N) s velikostí ledgeru: full-journal re-scan každý tick (found 2026-07-21, MEASURED, PRIORITY 1)

Ownerova stížnost „klik a nic se neděje" na aged světě = tick 6s→23s přes 3300 ticků.
ZMĚŘENO (cProfile, jeden run_tick, 3 světy):

| svět | tick | ledger.jsonl řádků | tick čas |
|---|---|---|---|
| fresh | 0 | 0 | 163 ms |
| serve_and_smoke | 6825 | 83 919 (13.6 MB) | 3 821 ms |
| aged_tick12276 | 12281 | 16 793 (2.9 MB) | 1 748 ms |

**NEškáluje s tickem ani report count** (vyšší tick 12281 má menší ledger → míň času).
Škáluje s **`ledger.jsonl` / `wallet_ledger.jsonl` line count**. 83 % tiku:
`run_all_guardians` (guardian_unified.py:16, KAŽDÝ tick) → `season_dominance.check_stagnation
(window_ticks=1000)` → `compute_dominance_metric` → `season_v1._market_metrics_from_journals`
+ **`wallet.compute_wallet_balances`** (0.51s tottime na 84k řádcích).

ROOT: `compute_wallet_balances(workdir)` (wallet.py:108) čte a parsuje CELÝ wallet_ledger.jsonl
každý tick (`for line in p.read_text().splitlines()`), a `_market_metrics_from_journals`
čte celý ledger + trade_events + wallet journal. **`window_ticks=1000` z check_stagnation se
downstream IGNORUJE** — tyhle funkce okenní parametr nemají. Neomezený append-only journal
re-scanovaný v plné délce každý tick = O(N)/tick, přesně třída CONTRACT-19b (bounded reports).

NÁVRH (NEshipuji — economy=F ownerovo + „report first, do not restructure tick loop"):
(1) **snapshot wallet balances** — inkrementální fold při ledger append, compute_wallet_balances
čte bounded snapshot O(1) místo re-projekce N řádků (správný fix, matchuje CONTRACT-19b).
(2) levnější interim: **cadence-gate** check_stagnation na každý N-tý tick (guardian_unified
tick % N) — amortizuje N×, neřeší O(N) růst. (3) propagovat window_ticks do reads (tail-read),
ale wallet balances jsou kumulativní → windowed read dá špatné saldo bez snapshotu.
Doporučení: (1) snapshot. Golden dopad neověřen — economy truth, potřebuje owner + golden x2 diff.

**INTERIM (2) SHIPNUT 2026-07-21, commit 12d187f (owner rozhodl (b)):** check_stagnation
gatnut na každý 100. tick v guardian_unified.run_all_guardians (`tick % 100`). Měřeno na
aged světě (tick ~6825, 84k ledger řádků): **3821ms → ~750ms** na 99 přeskočených ticích;
100. tick platí plnou cenu. Latence detekce +100/1000 = 10 %. Golden-safe: golden suite 2×
byte-identická, game/golden/ beze změny (check_stagnation píše jen do ops/). Economy math
nedotčena — jen KDY guardian běží. **(1) wallet snapshot ZŮSTÁVÁ VE FRONTĚ jako pravý fix**
(O(1) inkrementální fold při ledger append; vlastní slice + vlastní golden proof, až bude
hra hratelná). Pozn.: zbylých ~750ms/tick na aged světě je jiná menší ledger-related režie
(ledger.append_entry, _read_jsonl) — mimo tento fix, kandidát pro snapshot slice.

## RESOLVED 2026-07-22 (6c44153): objective rewards never minted (snapshot aliasing)
Daily/weekly objective completion (daily_expedition -> key/dungeon_t1, daily_trade -> voucher,
weekly_* -> vouchers) emitted QUEST_REWARD_CLAIMED on the done-edge, BUT the tick_runner
prev-objectives snapshot stored a live reference to the dict apply_ux_tick mutates in place,
so the edge never fired and the reward was never claimed for any player. Fixed by copying the
done flag by value. This closed a silent progression sink: completing objectives granted nothing.
