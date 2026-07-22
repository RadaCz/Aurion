# Intent vs. reality — the current game against current intent (v1)

> **Purpose.** The owner's worry: "it runs, but is it what we designed?" This is the answer,
> so he doesn't have to remember anything. Report-only — **nothing fixed here.**
>
> **Baseline used (per NEXT, 2026-07-22):** current intent only — `docs/product/PRODUCT_TRUTH.md`
> (2026-07-12, SSOT) + `docs/product/GOLDEN_LOOP_CONTRACT.md` (loop shape) + what is actually
> **built and running** as of 2026-07-22. **MVP_SCOPE.md / GAME_CANON.md were NOT used** — they
> are stale (GAME_CANON still lists the dungeon and graphics as POST-MVP FORBIDDEN, both of which
> are now live).
>
> **Truth order:** runtime > tests > PRODUCT_TRUTH. Where a doc says "done" but the game differs,
> the game wins.
>
> **Where I looked (2026-07-22):** the live fresh world on `http://127.0.0.1:8080` — `beta/start`
> (village founds), `GET /api/game/status?player_id=` (the full surface list below), `GET
> /api/game/{hero,inventory,research,spells,factions,squads}`, `GET /api/game/map` (289 tiles, 8
> dungeon POIs), the served `world_config.json` (dungeon on). Plus `DEV_MAP.md`, and the owner's
> own confirmed playthrough (village founds → build → scout → raid → "Victory" replay → loot 120 +
> hero XP + first blood → market trade → research → quests 11/19 → incoming-raid threat).

## Headline

The **mechanics are all there and the core loop HOLDS end to end** — this is what the owner just
played. The single real gap is **the LOOK** (placeholder building sprites, ten stylesheets, a
scene that reads as forms), plus a handful of UX-clarity items PRODUCT_TRUTH already lists as
"what to work on now." His worry ("not 100% of what we designed") is largely unfounded on
mechanics; it is the *skin* that is unfinished — which is exactly the Tiny Swords work now
starting. Nothing core-loop is MISSING.

## The map

| Feature | Designed to do (current intent) | What the game actually does now | Verdict |
|---|---|---|---|
| **Found village / spawn** | Player enters, a village founds with resources + a map tile | `beta/start` mints a player + village; `status.village` has id/x/y/resources; tick fresh (13) | **HOLDS** |
| **Village / fields view** | Ring shows level + production; build queue | `village.buildings` (hq/farm/barracks/clay_pit/iron_mine/lumberyard/crop_field), `field_slots`, `building_projections`, `production`, `caps`, `storage_bonus` all present | **HOLDS** |
| **Build → queue → resources** | Queue a build, it consumes/produces, resources tick | `quick/build`; `build_queue`/`queues`; production per tick; owner saw "buildings raise" | **HOLDS** |
| **Train units / Barracks soft-lock** | Army unlocks progressively; militia early, archers/scouts after Barracks | `quick/train`; `troops`/`troop_upkeep`/`unit_economy`; barracks slot present; PRODUCT_TRUTH item 7 honored (soft-lock banner) | **HOLDS** |
| **Map / world / fog / targets** | Map always shows meaningful state; server target deck | `GET /map` = 289 tiles + 8 dungeon POIs; `target_deck` (6 scout targets), `map_guidance`; fog via seen_tiles | **HOLDS** |
| **Scout** | Real scout unit reveals a target | `target_deck` scout entries + `SCOUT_SEND` / `quick/scout`; owner scouted | **HOLDS** |
| **Raid / combat / battle replay** | Attack resolves; a readable report + replay | owner played it: raid → "Victory" → battle replay; `reports_recent`, `last_action_report` | **HOLDS** |
| **Rewards / first-win loot floor / hero XP** | Winning grants loot + commander XP; first blood floor | owner saw 120 clay/iron/wood + hero XP + first-blood bounty | **HOLDS** |
| **Quests / taskmaster / golden path** | Taskmaster guides; quest rail; claim rewards | `quest_rail`, `questline_id`, `weekly_quest`; owner saw quests 11/19 | **HOLDS** |
| **Objectives (daily/weekly rewards)** | Complete an objective → mint a reward (key/voucher) | `weekly_quest` present; ux-gated on the played world (serve_and_smoke enables quest_rewards). NOTE: the done-edge reward mint was broken until 6c44153 (this session) — now mints once | **HOLDS** (recently fixed) |
| **Hero / commander (awaken, level, XP, fatigue)** | A commander that grows and leads raids | `status.hero` (awakened/level/fatigue/spell_cooldowns); owner saw commander XP | **HOLDS** |
| **Dungeon (key → run → gear)** | Enter a dungeon, spend a key, get hero gear; tier gates on level/equipment | dungeon LIVE on the played world (`run_enabled`/`require_dungeon_key`/`hero_model_enabled`=True); 8 dungeon POIs; `dungeon_keys`, `dungeon_key_tier_gating` | **HOLDS** |
| **Hero gear (drop → equip → salvage → craft)** | Gear that makes the commander stronger | `gear_by_role`, `gear_combat`, `gear_crafting`, `unitgear_owned`, `salvage_shards`, `inventory`; the dungeon→key→gear→stronger-commander chain PRODUCT_TRUTH names as depth | **HOLDS** |
| **Expeditions (D&D text adventure)** | Send hero on a choice-driven expedition; auto-claim reward | `active_expeditions`; EXPEDITION_SEND/START/CHOOSE with auto-claim on the resolving choice | **HOLDS** |
| **Research** | Lab-gated tech tree with effects | `research_surface`/`research_active`/`research_queue`; `/research` tech+state+effects; owner used it | **HOLDS** |
| **Market / trade (resource + NPC trader)** | Post/accept offers; a tutorial NPC trade that always works | owner traded; `crafting`/`craft_suggestion`; NPC-offer pile-up that crashed beta/start fixed this session (91c7119) | **HOLDS** |
| **Threat / defense / retaliation / sieges** | Incoming raids create a threat the player answers | owner saw incoming-raid threat; `pvp`, `sieges`, `troop_upkeep`, defense surface | **HOLDS** |
| **Squad gear (blueprint → craft → arm villagers)** | Craft kits and arm villager squads | `squad_gear` surface + crafting present; the squad_workshop UI is "phase 2, partially open" (DEV_MAP) | **PARTIAL** — surface live, UI depth incomplete |
| **Magic / spells (alchemy, enchant, hero mana)** | (not named in PRODUCT_TRUTH's VS1 loop) | `status.magic` + `/spells` = alchemy, enchant, hero_mana, learned, catalog — a whole system with surfaces | **SHIPPED, UNDOCUMENTED** — exists in the running game, absent from current VS1 intent |
| **THE LOOK / visual skin** | (PRODUCT_TRUTH "work on now": readability, single CTA, one CSS rule/layer, map skeleton) | Grey placeholder building SVGs, ten stylesheets, text-on-empty-scene. Mechanics render, art does not. This is the owner's "looks like shit." | **PARTIAL** — the one real gap; the Tiny Swords slices address it |

## UX-clarity items (from PRODUCT_TRUTH "what to work on now") — quick status

These are polish, not missing features: victory overlay only on real victory (**held** — B1 dungeon
truth this session), single primary CTA (**mostly held**), CSS authority / one-skin (**open — the
CSS diet, a later Tiny Swords slice**), field ring readability (**held**), reports as gameplay copy
not forensic (**held**), map skeleton not blank spinner (**held**).

## Not gaps — explicitly out of current scope (PRODUCT_TRUTH "what NOT to work on")

Present as backend/surfaces in the running game but **deliberately deferred — do NOT count as gaps**:
alliance UI depth (`alliance`, `alliance_season_surface`), social/mafia/governance
(`social_surface`, `mafia_surface`, `governance_surface`), season/midgame/retention arcs
(`midgame_surface`, `retention_surface`, `content_arc`), broader market expansion. And fully
out-of-scope: DAO / P2E / token / NFT / wallet, public deploy / Stripe, Studio billing, lore/fiction.

## Bottom line for the owner

Nothing in the **core VS1 loop is MISSING** — every step you designed is built and you played it.
Two things are **PARTIAL** and worth knowing: **squad gear** (surface live, UI thin) and, above all,
**the visual skin**. One thing is **shipped but undocumented** (the magic/spells system) — record it
in PRODUCT_TRUTH if it stays, or gate it if it's noise. **The highest-value work is the LOOK**, which
is what you're now starting. You do not have a design-vs-reality mechanics problem; you have a skin
problem, and you're already on it.
