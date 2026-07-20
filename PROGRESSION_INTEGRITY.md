# AURION — PROGRESSION INTEGRITY (durable findings)

> **Covers:** numeric/structural contradictions BETWEEN systems — where one system demands
> something another system cannot deliver. These are not bugs in a handler; they are design
> holes that only appear when you measure two systems against each other.
> Kept here because they must survive sessions. Verified findings carry file:line.
> Companion to `GAME_CONTRACT.md` (what the game must do) — this file records where it can't.

_Last updated: 2026-07-20 (write↔read map added)_

## Verified holes (measured, with citations)

### P1 — CORRECTED 2026-07-20: room 1 is fine; the wall is room 2 and attrition
> **This finding was wrong as originally written, and I wrote it.** The claim "the easiest
> dungeon room is unwinnable by design" came from reading defender LOSSES in the battle
> report instead of the room's own status. Re-measured against the real, unpatched formula:

    8 bare militia   -> r1:FAILED  r1:FAILED  r1:FAILED  r1:FAILED       (never advances)
    8 geared units   -> r1:ACTIVE  r2:FAILED  r1:ACTIVE  r2:FAILED       (room 1 CLEARED)

- So **room 1 already does exactly what the owner asked for**: 8 bare militia lose, 8 geared
  win, and gear is the deciding factor — article 7's promise holds at room 1 today.
  The defender formula at tier 1 / room 1 needs **no change**.
- The real wall is **room 2** (`5 + tier*2 + room*2 = 11` militia, `2 + tier + room = 5`
  archers = 16 defenders) and, behind it, **attrition**: what reaches room 3 depends on
  losses in rooms 1-2, so the rooms cannot be tuned independently.

**Calibration for the full 3-room run** (real battles, 8 geared vs 8 bare, tier 1):

| rooms 1/2/3 defenders | 8 geared | 8 bare |
|---|---|---|
| (9,4) (11,5) (13,6) — today | r1 clear, **r2 fails** | r1 fails |
| (9,4) (10,5) (11,6) | r1 clear, **r2 fails** | r1 fails |
| (9,4) (9,5) (9,6) | r1, r2 clear, **r3 fails** | r1 fails |
| (8,4) (9,4) (10,5) | r1, r2 clear, **r3 fails** | r1 fails |
| (9,4) (8,4) (10,5) — rooms 2-3 x0.75 | **r1, r2, r3 CLEARED** | r1 fails |

Only the last clears the run. Note it makes room 2 *weaker* than room 1, which contradicts
the stated pacing intent (`room 1 low / room 2 pressure / room 3 boss`,
`dungeon_raid.py:444-452`). **That trade-off is a balance decision, not a mechanical fix** —
either the pacing intent changes, or the party must arrive at room 2 stronger (more gear,
hero contribution, or healing between rooms). Escalated rather than silently picked.

Still open and unchanged: the squad cap 8 is hardcoded at `tick_runner.py:10245-10258`
(should be config), and P3 — the two entry paths count units differently.

#### Gear delta (measured 2026-07-20) — why room 1 works
Real `DUNGEON_RAID` at tier 1 / room 1, squad of 8, from the battle report's own
`squad` block:

| squad | base atk/def | gear_delta | final atk/def | outcome |
|---|---|---|---|---|
| 8 bare militia | 16 / 8 | 0 / 0 | **16 / 8** | wiped: lost 8/8, defender lost 1 |
| 8 with `unitgear/spear_t1` | 16 / 8 | +8 / +8 | **24 / 16** | lost 4 militia, 0 spear_t1; defender lost 4; survivors `{militia 4, spear_t1 8}` |

- Gear is worth **+50% attack, +100% defense** at this scale — and that is exactly enough
  to turn room 1 from a guaranteed wipe into a clear. (The "still not a clear" line that
  stood here was my misreading of defender losses; the room status says otherwise.)
- Equipping is via `EQUIP_VILLAGERS` (unitgear/* -> `village.militia_gear`); the geared
  units appear in the report as a distinct `spear_t1` role alongside the militia.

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

## Method that finds these

Reading one system never reveals them. They only appear when you take a requirement
(quest condition, gate, cap) and trace it to the system that must satisfy it, then compare
the two with real numbers. Every hole above was found that way; none was visible in review.
