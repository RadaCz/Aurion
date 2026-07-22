# AURION — The Finished Game (Design v1)

> **Covers:** the complete design of a finished AURION, derived from a 7-dimension
> critical audit of the running game (2026-07-22). This is a blueprint for *finishing*
> the systems that already exist — not a new game. Every design choice below closes a
> **measured** finding (cited `file:line`). Numbers marked **[OWNER]** are balance/feel
> calls for Radek to approve; everything else is wiring/correctness/copy I can land.
>
> Truth order for this doc: runtime > tests > older docs. Audit method: one live
> Playwright playtest (fresh guest, tick 159) + six subsystem readers over config and
> engine code, cross-checked at the boundary. Full finding list: `reports/` telemetry,
> `.agents/fable/PLAYTEST_FINDINGS.md`, and the audit digest.

---

## 0. The one-paragraph diagnosis

**AURION is a well-built machine whose feedback and reward wiring has been cut.** The
engineering shell is release-grade: zero console errors across ~10 playtest sessions, the
full loop runs end to end (found village → build → train → scout → raid → battle replay →
loot → expedition → dungeon), mobile and Czech locale work, and the first-victory moment is
genuinely good. But underneath, the systems no longer talk to each other, so the game *plays
like a to-do list that completes itself with no stakes*:

- **Combat has no payoff** — a won raid loots **0** resources (`battle_v1.py:1087`, live
  `loot_percent` lands as 0.2%), while the scout UI promises 30% (`scout_intel_v1.py:252`).
- **Every decision is fake or hidden** — tactics change outcomes by ≤1 unit; the one real
  choice (dungeon breach/hold/gamble) is hardcoded to `"hold"` (`combat.js:1449`).
- **The midgame loops don't close** — dungeon keys land in `inventory.json` but are read and
  spent from `items.json`, so the tier ladder is severed and quest 12/19 can never complete;
  8 of 10 research nodes have no runtime consumer; craft needs 10–20 shards and a dungeon
  yields ~0.7.
- **The economy never says no** — start ~500/resource, costs 2–6, quest chain done in ~2
  minutes; storage caps then fill in 6–12 minutes and silently void production and rewards.
- **The game lies and goes quiet** — warehouse "+250" delivers +200; raw ids leak
  (`tutorial_keyrun`); the fantasy set up in the entry flow is never mentioned again; only 1
  of 5 first-hour achievements is celebrated.

None of this is a "we need more systems" problem. **The finished game is the systems that
already exist, reconnected, tuned to bite, and made honest.** That is the whole design.

---

## 1. Player fantasy & tone — *the borderlands campaign*

**Who am I?** A commander chosen by a broken kingdom to raise a settlement in the wild
borderlands, hold it against bandits, and grow strong enough to matter. This fantasy already
exists — beautifully — but **only in the entry flow** (`en.js:424–461`: *"Your people crossed
the mountains with nothing but carts and hope"*, *"Bandit camps prowl these plains — they
will come for your grain"*). Then the game switches to a spreadsheet voice and never mentions
it again. NPC camps become *"NPC"*, the raiders become *"NPC raiders"*, the word *Aurion*
survives only in a footer.

**Design rule — the fantasy continues.** The finished game keeps one voice from minute 0 to
minute 60:

- NPC camps are **bandit camps** (Weak Bandit Camp / Fortified Bandit Camp / Bandit
  Stronghold). Fixes the identity break (`en.js:68–70, 574, 838, 1651`).
- Retaliation is **"Bandits are marching on your grain"**, echoing the entry promise.
- The first victory and the threat banner reference the player's chosen **faction/doctrine**
  (the `{faction}` params already exist in the entry keys).
- No dev-speak in player copy: kill *"D&D-style faucet"* (`quest.t2_dd_expedition.desc`),
  *"Get a key minted"*, *"Outcomes are deterministic and replayable"*, *"Complete DD
  expedition"*, *"no village in truth state"*. One voice pass over ~8 cited keys.

**Audience (13–18 + adults):** the tone target is *grounded fantasy, not grimdark, not
cutesy*. Confident, concrete, a little dry — a strategist's field ledger. That voice is
already proven in the entry flow and the scout flavor (*"Something lives here — send scouts
first."*). We just extend it everywhere. Tone consistency today is ~3/5; the target is 5/5
by making one voice win.

---

## 2. The core loop

Two nested loops. The minute-to-minute must always offer a **real choice**; the
session-to-session must always offer a **reason to return**.

### 2.1 Minute-to-minute (the Travian heartbeat)

```
   WANT ──▶ WAIT ──▶ EARN ──▶ SPEND ──▶ FIGHT ──▶ GROW ──▶ (new WANT)
    │                                                          │
    └──────────────── each turn of the loop raises stakes ─────┘
```

Today this loop is broken at **WAIT** (nothing costs enough to wait for), **FIGHT** (no
loot, no real decision), and **GROW** (power gains are invisible or severed). The finished
game restores all three:

- **WANT/WAIT/EARN/SPEND** — rebalanced economy (§3) so the next building or squad costs
  ~30–90 seconds of income. The player looks at the resource bar and *decides*.
- **FIGHT** — combat pays (loot restored, §4.1), and every fight offers a pre-battle choice
  that matters (tactics that bite, or breach/hold/gamble surfaced, §4.2).
- **GROW** — dungeon → key → gear → stronger commander is reconnected end to end (§5), so
  the player *sees* themselves get stronger and returns to a harder dungeon.

### 2.2 Session-to-session (the return hook)

The reason to close the tab and come back tomorrow:

1. **Something is cooking.** A build/research/expedition finishes while you're away — the
   welcome-back panel already exists (`13e6249`); it just needs real stakes to matter.
2. **A daily key.** The daily-expedition objective mints one dungeon key per real day
   (`objectives_rewards_v1.json`). The finished game makes this a *visible* headline (§5.4),
   so "I have a key waiting" is a reason to log in.
3. **A rival on the map.** After the tutorial, the game must point at *something* — a
   post-chain goal (§6.4). Today it points at nothing (and regresses to "send your first
   raid"). That void is the single biggest retention leak past minute ~15.

---

## 3. Economy & pacing — *make the game say no*

The pacing disease is **inverted** from the usual: there are no dead waits >60s in the
chain, but nothing is worth waiting for either. The fix is not "add waiting" — it's "make
the first hour a sequence of affordable-but-not-free decisions."

### 3.1 Rules (how resources work in the finished game)

- **Four resources:** Wood, Clay, Iron (cap shared), Food (own cap, upkeep sink).
- **Production** = `tile_base × rate × villagers × faction_bonus`, floored per tick. Tick =
  3s. **Fix:** accumulate production in milli-units so faction bonuses and small rates don't
  floor to zero (`production_engine.py:586`, factions invisible today — carry the fraction
  like `villagers.progress_milli` already does). **[not OWNER — floor-error carry]**
- **Storage caps** teach a countermove. Today caps fill in 6–12 min and silently void
  production and quest rewards (`production_engine.py:213`). **Fix:** (a) **one** cap formula
  — production_engine's is the UI SSOT; delete the disagreeing `tick_runner` 1500/+200 path
  (`tick_runner.py:1266`); (b) a resource-bar **at-cap warning**; (c) quest-reward claim is
  **clamp-aware** and says *"storage full — build a warehouse"* when a reward would be lost.
  **[not OWNER — correctness + copy]**
- **One warehouse number.** The "+250" preview vs "+200" tick is two engines
  (`action_preview_v1.py:127` vs `tick_runner.py:1266`). **Fix:** the preview reads the same
  formula the tick applies. **[not OWNER — the game must not lie about its own numbers]**

### 3.2 The tension curve (proposed numbers — **[OWNER]**)

The chain today finishes at tick 38 (~114s) with ~600 of every resource and zero waits. The
finished curve makes each guided step cost ~30–90s of income:

| Step | Today | Proposed | Why |
|---|---|---|---|
| Start resources | ~300–550 each | **~120–180 each** | So the first barracks is a *decision*, not a checkbox |
| L1 build cost | 2–6 | **20–60** (scales 1.6–1.75×/lvl) | ~30–60s of income per early building |
| Build time | 15s flat-ish | **30–90s**, rising with level | Anticipation; Travian's first builds are ~1–2 min |
| HQ cost | **0 at every level** (`economy_costs.py:34`) | real curve (~8/6/5/3 @1.75×) | The central gate building is a placeholder today |
| Troop train time | **flat, ignores qty** (100 militia in 6s, `unit_economy.py:40`) | `base × amount`, capped/batch | Kills the mass-raid-spam dominant strategy |
| Attack cooldown | **0** (live params) | small nonzero | Raiding is a paced decision, not a clicker |
| Upkeep | **disabled** (`conflict.upkeep.enabled=false`) | on, bounded to supply | Army size is a real trade-off vs food |

> **Config-integrity blocker first (not OWNER):** `mvp_balance.json` is **dead config** —
> `balance_v2.json` shadows it completely in `_load_balance_config`, so tuning `mvp_balance`
> changes nothing (and this is *why* upkeep/cooldown/fatigue-regen are silently off). Before
> any number tuning lands, `_load_balance_config` must deep-merge (v2 wins on conflict) and a
> guard test must assert `resource_rate_per_tick` reaches runtime. Otherwise the owner tunes a
> file the game ignores.

**Add a warehouse/granary quest** right after barracks (§6.2) so the player learns the cap
countermove *inside* the tutorial, exactly when the first cap hits.

---

## 4. Combat as a decision space

Combat is the game's most *complete* system (3-phase resolver, morale rout, 9 tactics,
counter matrix, 28-unit roster) and its most *wasted* — almost none of it reaches the player
as a decision. The finished game turns the existing machine into real choices.

### 4.1 Loot — the change that unlocks everything **[OWNER for the %, not OWNER for the lie]**

**A won raid must pay.** Today `loot_percent` lands at 0.2% → a t1 camp (300 stock) loots
`300×20//10000 = 0` (`battle_v1.py:1092`). Only the first-win floor (120/res) ever pays.
Militia cost 6 each and a raid loses 1–3, so raiding is **strictly negative-sum after minute
~10** — which empties the *entire* combat decision space (troop count, target, tier, risk all
pay the same: nothing).

- **[OWNER]** Raise NPC-camp loot to Travian territory (~20–30% of camp stock, or a per-tier
  bounty floor keyed to what the camp "holds" in `npc_camps_v1.json` refill).
- **[not OWNER]** Scout intel's 30% estimate (`scout_intel_v1.py:252`) and the engine's actual
  percent must read from **one constant**, so the promise can't lie. This is a correctness fix
  regardless of what number the owner picks.

### 4.2 Real pre-battle decisions

- **Surface breach / hold / gamble in the dungeon.** This is the *only* pre-battle knob that
  measurably flips winners at marginal strength (breach +20% dmg/+20% loss, gamble +50%/+50%
  loot/+30%, hold −20% loss) — and the UI hardcodes `"hold"` and never shows it
  (`combat.js:1449`; zero breach/gamble refs in `aurion_web/js`). **Fix:** three buttons with
  honest stake text from the modifier config; backend already accepts the field. **[not OWNER]**
- **Make field tactics bite, or collapse the picker.** The full tactic picker
  (`combat.js:590`) is *inert* — measured across 6 attacker × 4 defender tactics, the winner
  never changed and losses differed by ≤1 unit, because ±5–15% multipliers rarely cross a
  whole-unit threshold at 10–20 unit scale. **[OWNER]** Either widen multipliers to ±25–40%
  and/or give tactics rock-paper-scissors relationships, **or** collapse the picker until the
  numbers are real. A fake decision is worse than none. (Also dedupe `AMBUSH_SCREEN`, defined
  twice in `tactics_v1.json` — the second, weaker variant silently wins.)

### 4.3 Composition that reads

Today the only army rule is "more units, prefer archers." The counter matrix *cannot fire*
for core units: militia/archer/scout have no `anti_*` tags, so no rule in `counters_v1.json`
triggers; counters are attacker-only; casualties are hardcoded militia-die-first
(`battle_v1.py:936`).

- **[not OWNER — mechanical symmetry]** Give core units mutual tags the rules engine already
  reads (militia→`infantry`, archer→`archer`/`ranged`), and apply counters to **both** sides.
- **[OWNER — magnitudes/content]** Add 2–3 core-tier counter rules and vary bandit-camp
  `refill_troops` per variant, so different camps genuinely want different squads. That is the
  moment composition becomes a choice instead of a bigger number.

### 4.4 Three distinct verbs (not one re-skinned slugfest)

Field raid, dungeon room, and defense all resolve through the same `resolve_battle_v1` with
militia+archer stacks — so nothing builds mechanical curiosity. Meanwhile the mechanically
*distinct* `raids.py` resolver (hit-and-run coefficients, loss-only-on-failure, a villager-
wounding economy interlock) is **dead code from the player's seat** — only reachable via
`intent='raid'` which no UI ever sends (`tick_runner.py:7440` default `'battle'`), and its
counter-loot bonus reads the wrong schema keys.

- **Decision (not OWNER):** either wire `intent='raid'` as a real player verb — *fast,
  loot-focused, no-siege, but villagers can be wounded* — giving raids a genuinely different
  risk/reward from a full battle, **or** delete the path per SPRAWL rules. The finished design
  **keeps it**: "Raid" (fast, cheap, loots, risks wounds) vs "Assault" (full battle, takes the
  camp) is exactly the kind of legible choice the game is missing. Fix the `rules/bonus_bp`
  schema mismatch and route villager-wounding through the live path.

### 4.5 Retaliation — the first-hour tension beat

The defense decision layer is genuinely good — a warning window (8 warn + 6 travel ticks ≈
56s), patrol-to-cancel, wall, train, all priced from the real economy (`defense_decision.js`,
`threat_retaliation_v1.py:888`). But **it never fires in the guided hour** (§6.3), and when it
does the strike caps at 20 militia forever and steals ~0 (same 0.2% loot bug), so any
established army auto-wins. **Fix:** (a) make the chain actually reach the retaliation
threshold (§6.3); (b) **[OWNER]** scale retaliation strength with player army size/wins, not
just threat, and give a *lost* defense a visible cost (building-damage tick or the wounded-
villager production hit — the `villager_pool` interlock already exists, just unreachable).

Keep the gentle casualty curve (a wiped starter army rebuilds in <1 min) — it's the right
onboarding foundation. It only feels consequence-free today because *both* ends of the
risk/reward scale are zeroed (no loot, no defense teeth). Restore both ends and casualties
find their weight.

---

## 5. The midgame machine — *close every loop*

The intended dependency graph exists on paper; **three of its five feedback edges are severed
at runtime.** The finished game reconnects them so playing one system visibly powers another.

```
  EXPEDITION ──earns──▶ KEY ──opens──▶ DUNGEON ──drops──▶ GEAR ──equips──▶ STRONGER COMMANDER
      ▲                   │                 │                │                     │
      │                   │ (t2/t3 keys     │ salvage        │ craft               │ deeper
   RESEARCH ◀──buffs──────┘  from clears)   ▼                ▼   dungeons ◀─────────┘
  (sharpens expeditions   ⚠SEVERED    SHARDS ──▶ CRAFT ──▶ better GEAR
   & dungeon runs)                    ⚠negative-EV      ⚠research inert
```

### 5.1 Keys: reconnect the ladder **[not OWNER — the #1 blocker]**

Dungeon-cleared keys are written to `inventory.json` (`dungeon_raid.py:1345`) but the key
gate and the HUD read/spend from `items.json` (`status_cli.py:1771`, `items.py spend_items`).
So a t1 clear's 20% chance at a t2 key — *the whole point of climbing* — never appears and
never opens a t2 dungeon. Combined with the client rerouting `quick/dungeon_enter` into a
raid path that spends no key (`combat.js:1419`), **quest 12/19 "Spend a dungeon key" can never
complete**, and quests 13–19 are unreachable via guidance. **Fix:** route the legacy key-drop
through `mint_items` (or flip `dungeon_rewards_use_items=true` in the live profile) so drops,
gate, and HUD share one store; make the dungeon-enter path actually spend the key; add an
exactly-once test that clears a t1 with a forced key roll and asserts `keys_owned` increments.

### 5.2 Research: make it real or hide it **[OWNER for effect sizes]**

8 of 10 startable nodes have **zero** runtime consumers (`travel_duration_delta`,
`scan_cooldown_delta`, `dungeon_cooldown_delta`, `expedition_gold_bonus`, … — grep-confirmed
unused); only `build_duration_delta` is read. The identity tree's expedition/dungeon bonuses
apply only on a `tick_runner` path the UI never calls, while the canonical
`apply_expedition_choose` has zero research references — yet the hall banner promises *"research
sharpens your expeditions and dungeon runs"* (`en.js:218`). **Fix:** wire the two `pve_mastery`
nodes into the canonical expedition/dungeon path (loot/stat mod, key/gear roll bonus), rewrite
the other node descriptions to their *real* effects, and hide nodes that can't be hooked this
cycle. Research is sold as the multiplier for the whole midgame — an inert multiplier kills the
reason to build the lab and the long-term-planning fantasy a Travian-like lives on.

### 5.3 Gear & craft: stop the negative-EV reroll **[OWNER for the numbers]**

Craft demands 10–20 shards (`game_gear_law_contract_v1.json`), salvage yields 1–2, a t1 clear
drops ~0.7 usable shards, and crafting rarity X consumes the token salvaging X yields — so you
destroy ~12 items to receive **one random item of the same rarity**. A teenager does that math
once and never salvages again. **Fix:** either shards craft **up** one rarity (12 rare_shard →
a random *rare*) or cut costs to ~3–4 and let higher-rarity salvage yield 2–3. Numbers live in
one contract file; the exactly-once tests already pin the mechanics.

Also: **dead currencies must live or leave.** `book/basic` mints on every expedition success
with no UI spend; gear affixes `loot_boost` and `loss_reduction` are display-only (only
`damage_boost` is consumed). **Fix (not OWNER):** wire `book/basic` to the existing research-
book picker (backend complete) and implement `loot_boost` as a dungeon-clear multiplier /
`loss_reduction` in the dungeon battle path — or remove them from the drop pool. An epic
"+Loot" crown that does nothing teaches the player every tooltip lies.

### 5.4 Expedition: raise the payout, headline the key **[OWNER for loot, not OWNER for the key headline]**

A 4-choice narrative expedition resolves to *"+15 wood"* — less than the mines made while
reading the scene (`woods_01.json`). Its real reward (a dungeon key) arrives via silent auto-
claim, so the player never learns *"expeditions are how I earn keys."* **Fix:** **[OWNER]**
raise terminal loot ~5–10× (one building level's worth); **[not OWNER]** make the key the
**visible headline** of the claim moment every time — the `keyEarnedToast` exists
(`expedition.js:309`) but only fires on a count delta the `inventory.json` split can mask (so
§5.1 fixes this too).

**And show the expedition itself.** Today the guided expedition resolves as *five toasts from
the village tab* — the D&D scene the game is proud of never appears. **Fix (not OWNER):** the
guided expedition CTA **opens the expedition modal with its choices** instead of executing it
(§6.5).

### 5.5 Hero XP: one formula **[not OWNER — correctness]**

Two conflicting level formulas: expeditions *spend* XP in a while-loop (`expeditions.py:715`),
then every hero `_load` recomputes `level = 1 + xp//100` and discards it (`heroes.py:39`). A
hero at 95 XP claims a +6 expedition, "levels up" in the toast, then reads level 1 with 100 XP
destroyed — while the t2 dungeon gate reads the derived formula. **Fix:** delete the spend-XP
loop; the derived level is the single formula; rescale expedition XP (~25–40/success **[OWNER]**)
so ~3 expeditions reach level 2. Reproducing test: claim at 95 XP, assert XP monotonic and
level consistent.

### 5.6 Escalation: repeatable, rising stakes **[OWNER-ish content decision]**

Tiered PvE is a cul-de-sac: exactly 2 t2 sites + 1 t3 site per world, `CLEARED` never resets
until season end, every t1 run is 3 auto-`hold` battles. After ~3 special runs, tiered content
is exhausted. **Fix:** make t2/t3 keys open **any** cleared t1 location at raised tier (reusing
existing content as repeatable higher-stakes runs) and surface the breach/hold/gamble choice
(§4.2) so each run has a decision. That converts a finite ladder into the "one more run, higher
stakes" pull the midgame needs. The **market** eventually closes the dead-currency loops (sell
surplus books, buy the missing 12th shard, trade a spare key) — the `item_market` backend
exists for `book/`/`key/` prefixes; surface those first when item trading is prioritized.

---

## 6. Progression & motivation

### 6.1 The problem with today's chain

The 19-quest chain (`tutorial_questline_vs1.json`) is genuinely well-railed for quests 1–14 —
every objective has a one-click primary action the backend accepts. But it has three failure
points: a **silent grind wall at quest 15** (craft, §5.3), the **severed dungeon at 12** (§5.1),
and a **narrative blank at quest 8** (threat, §6.3) — plus a **void after 19** (§6.4).

### 6.2 The redesigned chain (structure, not a rewrite)

Keep the spine; fix the sequence and the rewards:

1. Found Village → 2. Crop Field → 3. Barracks → **NEW: Warehouse** (teach the cap countermove
   exactly when it first bites, §3.1) → 4. Train 3 Militia → 5. Train Scout → 6. Scout a Target
   → 7. **Raid** a Bandit Camp (win) → 8. **Second aggression beat** (raid #2 *or* claim a
   tile) that pushes threat to the retaliation line → 9. **Survive the Bandit Counterattack**
   (the defense beat, §6.3) → 10. Build the Forge → 11. Send an Expedition *(opens the scene,
   §6.5)* → 12. Arm a Villager *(opens the Forge)* → 13. Spend a Dungeon Key *(now reachable,
   §5.1)* → 14. Finish a Dungeon Run → 15. Salvage → 16. Craft *(now affordable, §5.3)* → 17.
   Research → 18. Build the Marketplace → 19. Complete a Trade → **20. Act I complete →
   post-chain goal (§6.4).**

**Reward re-theming [OWNER for amounts]:** every reward should feed the *next* quest's real
currency, not hand out more wood. Quest 10 → a key fragment; 14 → +2 shards; 15 → +4 shards
(also softens the craft wall); 20 → a **visible capstone** (title/banner/cosmetic), not +40
food. Today all 19 rewards are 30–60 raw resources — 10–20% of a stock the player never runs
out of, while the actual gating currencies (keys, shards, gear) come from *separate hidden
machines* and never from a quest.

**Drivability guarantee [not OWNER]:** every active quest state must have **≥1 enabled action**
or an explicit truthful wait-reason with a count/ETA (*"3/10 shards — clear another dungeon"*).
A disabled `api:null` guidance card standing in as the primary rail (as at quest 15 today) is a
bug class — add a corridor assertion.

**Config-content guard [OWNER for placement]:** quests 12–15 only work because `AURION.cmd
play` applies a world profile that flips `dungeon.run_enabled` / `hero_model_enabled` /
`require_dungeon_key` ON — raw-minted worlds ship the same 19-quest UI with dungeons OFF. Move
those flags into the minted default for *player* worlds (keep goldens on a separate baseline),
or add a guard asserting any world running `tutorial_vs1` also has them ON.

### 6.3 The threat beat — make the promise true **[OWNER for the numbers]**

Quest 8 promises *"an enemy is preparing to strike back"* and completes with **zero player
action** — one raid gives exactly threat 35, the quest needs 35, retaliation needs 60. So it
self-completes invisibly, the CTA "Check the Map" shows nothing, and the entire ~600-line
defense stack is dark content. **Fix:** give the chain a real second aggression beat (raid #2
or a tile claim, +25/+35) that crosses 60, then a **survivable scripted retaliation** with the
defense UI — the one tension beat of the first hour, currently a blank. (Owner picks: raise the
quest's own threshold and add the second beat, *or* lower `retaliation_threshold` so raid #1
schedules the counterattack. Either way the copy must match what actually happens.)

### 6.4 After the tutorial — a goal, not a regression **[not OWNER for the bug]**

Today `build_quest_rail` returns `{all_complete: true}` and **drops `first_combat_done`**
(`quests_v1.py:1215`) — so `player_flow` reads it as False, the anti-farm gate turns off, and
the board **regresses to "Send your first raid on an NPC camp"** with first-timer copy. The
game literally forgets the player's progress in its own voice. **Fix (one-line + test):** the
`all_complete` payload carries `first_combat_done: true`. Then **[design]** add a single
post-chain goal surface — even one card: *"Act I complete — hold your territory / beat your
best raid / reach the tier-3 cave."* This is the highest-value retention fix past minute ~15,
because right now the answer to "what next?" is *nothing*.

### 6.5 Stop the taskmaster from playing the game

The deepest fun problem isn't a bug — it's that **the taskmaster plays the game for the
player.** The entire first hour is "click the gold button, read a toast." The D&D expedition
resolved as five toasts with no scene; "Arm a Villager" completed without the Forge ever
opening. A teenager makes ~**one real decision** in the first 30 minutes. **Fix [not OWNER —
wiring]:** guided CTAs for *showcase* systems **open their surface** (expedition → the choice
scene; arm-villager → the Forge; dungeon → the breach/hold/gamble modal) instead of executing
them. Keep one-click only for pure economy chores (build/train). The depth the game already has
must be *seen* to count.

---

## 7. Feedback & juice — *celebrate the player*

Only **1 of 5** first-hour achievements is celebrated. The first-victory overlay
(`shell.js:463`) proves the game knows how — everything before it is silence or a 0.9s flash.
There is no dopamine between minute 3 and the first raid (~minute 20). **Fix (not OWNER — reuse
existing patterns, copy + existing CSS):**

| Achievement | Today | Finished game |
|---|---|---|
| First build done | 0.9s CSS flash, silent feed row | Toast + building glow naming the building **and its effect** |
| First unit trained | silent feed row | *"+N Militia ready"* toast + Army-tab pulse |
| First victory | full overlay ✓ | keep it — it's the model |
| Commander level-up | **nothing** (no level-diff detection exists) | Level-up banner (detect `hero.level` increase in `refresh()`, same diff pattern as build-completion) |
| Chapter done | a feedback questionnaire | a **celebration** first, feedback after |

**Honesty is the deepest juice.** Every lie the audit found erodes trust in a numbers game:
fix the warehouse +250/+200 (§3.1), the raw `tutorial_keyrun` toast (`expedition.js:212` — the
`expeditionRouteLabel` humanizer sits 120 lines above, unused), the hardcoded Czech
`"⚔️ — Reporty"` in EN sessions (`world.js:1119–1120`), the CTA/toast mismatches ("Arm a
villager" → "Claim reward sent"), and the raid planner's phantom "Travel time: 5 ticks" on an
instant-resolving raid. And **make the march real** — the strongest natural dopamine ramp
(troops travelling, waiting for the report) is skipped when raids resolve in the same second.

**One primary CTA.** The three "what next" surfaces are ~70% collapsed already, but the Focus
chip still repeats the taskmaster title verbatim on the same screen, and idle ACTIVE ORDERS
shows three buttons under the one gold CTA (four CTAs in one column). **Fix (not OWNER):** drop
the duplicate Focus chip; replace the three idle buttons with one line deferring to the current
task.

---

## 8. The first 60 minutes, scene by scene

The concrete target experience of the finished game. Times are real-time at a 3s tick.

**0:00 — Arrival (the hook).** The entry flow plays: *"The old kingdom burned…"*, pick a
faction/doctrine, name your commander. Village founds on a pixel-art grass field (Tiny Swords,
owner's art pass in flight). The world talks: *"Bandit camps prowl these plains."*

**0:30 — First decisions with weight.** You have ~150 of each resource. The Crop Field costs
~40 — affordable, but so is the Barracks, and you can't have both yet. **You choose.** The
build takes ~40s; a timer runs; the resource bar climbs. When it finishes: a toast, a glow,
*"Crop Field — +6 food/tick."* First dopamine at minute ~1, not minute ~20.

**2:00 — The cap teaches itself.** Wood nears its cap; the bar flashes a warning. The next
quest is **Warehouse** — you build it, the cap rises, the bar breathes. You've learned the
economy's one countermove by *hitting* it, not reading it.

**4:00 — Raising the first squad.** Barracks up. Training 5 militia now *takes time* (scales
with count) and *costs food upkeep* — so you train what you can feed. You train a scout too.

**7:00 — Into the borderlands.** You send the scout. Intel returns: *"Weak Bandit Camp — ~40%
of their grain if you win, light defense."* The number is **honest** — it's what you'll
actually loot.

**9:00 — First blood (the payoff).** You pick **Raid** (fast, loots, risks a wound) or
**Assault** (takes the camp) — a real verb choice. Troops **march** (you see them on the map,
a timer, anticipation). The battle replay plays — morale bars, the rout. You **win**, and the
loot is *real*: ~120 of each plus the camp's grain. The victory overlay fires. First-blood
bonus. Commander earns XP.

**12:00 — Being noticed.** Your raids drew attention. A second beat pushes the bandits over the
edge: **"Bandits are marching on your grain — ~50s until they arrive."** Now the defense layer
lives: patrol to intercept, race a wall, or train defenders. You **choose**, the strike lands,
you survive (barely, the first time) — and you learn combat has two ends.

**18:00 — The Forge & the commander.** You build the Forge and **arm a villager** (the Forge
*opens*; you craft, you equip, the unit visibly upgrades). Your commander is awake and leveling.

**24:00 — The expedition scene.** You send your commander on an expedition — and the **D&D
scene opens**: branching choices, real stakes, *"Press on or turn back?"* It pays a building's
worth of loot **and** a dungeon key — and the key is the **headline** of the reward.

**32:00 — The dungeon (rising stakes).** You spend the key and enter tier-1 ruins. Three rooms,
each with **breach / hold / gamble** — you decide the risk. You clear it; gear **drops**; you
salvage some, keep the best. A t2 key drops (20%) — and it **appears in your HUD**, pointing at
a harder dungeon.

**45:00 — The loop has teeth.** You research a real buff (it sharpens your next dungeon), craft
an upgrade you can actually afford, trade surplus at the market for the shard you're short. Each
system *fed* another. You're measurably stronger than at minute 9, and there's a **tier-3 cave**
on the map you're not strong enough for yet.

**60:00 — Act I complete.** A capstone: a title, a banner, *"You held the borderlands."* And a
**next goal** — the tier-3 cave, or your best-raid record, or the season — so closing the tab
means *coming back*, not *finishing*.

---

## 9. What this version does better (finding → fix)

| # | Measured problem today | Finished-game fix | Gated? |
|---|---|---|---|
| 1 | Won raid loots 0 (`battle_v1.py:1087`); scout promises 30% | Loot pays; scout % and engine % share one constant | % is [OWNER]; the lie is not |
| 2 | Dungeon keys severed (`inventory.json` vs `items.json`); quest 12 unreachable | One key store end to end + spend on enter | not [OWNER] |
| 3 | Only real decision (breach/hold/gamble) hardcoded `"hold"` | Surface the 3 buttons | not [OWNER] |
| 4 | Tactics inert (≤1 unit swing) | Widen to bite, or collapse the picker | [OWNER] |
| 5 | Research 8/10 nodes inert; UI promises buffs | Wire pve_mastery to canonical path; honest descs | effects [OWNER] |
| 6 | Craft = negative-EV reroll (10–20 shards, 0.7/clear) | Craft up a rarity, or cut cost; salvage yields more | [OWNER] |
| 7 | Dead currencies (book, loot_boost, loss_reduction) | Wire to real effects or remove from pool | not [OWNER] |
| 8 | Economy never says no; chain done in ~2 min | Rebalance start/costs/times to ~30–90s decisions | [OWNER] |
| 9 | Caps void production/rewards silently; +250/+200 lie | One cap formula, at-cap warning, clamp-aware claims, honest preview | not [OWNER] |
| 10 | Threat parks at 35/60; retaliation never fires; quest 8 blank | Second aggression beat + survivable scripted counterattack | numbers [OWNER] |
| 11 | Post-chain void + regression to "first raid" | Carry `first_combat_done`; add a post-chain goal | bug not [OWNER] |
| 12 | Taskmaster plays the game; ~1 decision in 30 min | Showcase CTAs open their surface | not [OWNER] |
| 13 | Only 1/5 achievements celebrated | Toast/glow/level-up banner from existing patterns | copy not [OWNER] |
| 14 | Fantasy dies after entry; dev-speak; raw ids; CS-in-EN | One-voice copy pass; humanize ids; kill literals | not [OWNER] |
| 15 | `mvp_balance.json` dead config; fatigue never regens; hero XP double formula; train time flat; HQ free | Merge config; fix regen keys; one XP formula; scale train time; cost HQ | correctness not [OWNER]; magnitudes [OWNER] |
| 16 | Mass-raid-spam dominant (train qty free, cooldown 0, upkeep off) | Train time × qty, nonzero cooldown, bounded upkeep | [OWNER] |

**The through-line:** today the game *has* depth and *hides* it, *has* systems and *severs*
them, *has* a voice and *drops* it. The finished version changes almost no mechanics — it
**reconnects, tunes to bite, and tells the truth.**

---

## 10. Build order

Sequenced so honesty and wiring (which I can land) go first, and the owner's number decisions
are batched into one clear approval.

### Tier A — land now (not owner-gated; correctness / wiring / copy)

1. **Honesty copy pack** — humanize `tutorial_keyrun` toast; kill hardcoded-Czech `world.js`
   literals → i18n; scout-loot % reads the engine constant; NPC→bandit identity; kill dev-speak
   in ~8 keys. *(i18n + JS, no engine, no golden — lowest risk.)*
2. **Post-chain regression** — `build_quest_rail` all_complete carries `first_combat_done`.
   *(one-line + failing-first test.)*
3. **Warehouse +250/+200** — preview reads the tick's cap formula. *(correctness.)*
4. **Config integrity** — `_load_balance_config` deep-merges `mvp_balance.json`; guard test.
   *(unblocks every later tuning; correctness.)*
5. **Dungeon key store** — one store end to end + spend on enter + exactly-once test. *(the #1
   blocker; medium risk — verify goldens.)*
6. **Hero XP single formula** — delete the spend-XP loop + reproducing test.
7. **Surface breach/hold/gamble** — 3 dungeon buttons from the modifier config.
8. **Showcase CTAs open their surface** — expedition scene, Forge, dungeon modal.
9. **Juice pack** — build/train toasts + commander level-up banner (existing patterns).
10. **Dead currencies** — wire `book/basic` + `loot_boost`/`loss_reduction`, or remove.

### Tier B — owner's number decisions (one batched approval)

- Loot %: NPC-camp loot to ~20–30% (or per-tier bounty floor).
- Economy curve: start resources, L1–L5 costs, build times, HQ cost.
- Train time × quantity, attack cooldown, upkeep on.
- Craft: shards-up-a-rarity vs cut cost; salvage yield.
- Research effect sizes; expedition loot & XP scale; fatigue regen values.
- Tactics: widen vs collapse.
- Threat/retaliation numbers for the §6.3 beat; retaliation escalation curve.

### Tier C — content/design (after A+B prove out)

- The redesigned quest chain sequence + reward re-theming (§6.2).
- The post-chain goal surface (§6.4).
- Repeatable-dungeon escalation (§5.6).
- Item market for keys/books (§5.6).

---

_Design v1 — 2026-07-22. Grounded in the 2026-07-22 audit; every claim spot-verified at the
source. This finishes what exists; it does not add systems (per CLAUDE.md §0)._
