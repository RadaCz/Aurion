# Backend ↔ Frontend Gap Audit (v9)

> **Date:** 2026-06-28 · **Canonical UI:** `aurion_web/play.html`  
> **Method:** Each `status_cli.py` surface grepped in `aurion_web/js/*.js` + manual play-path review.  
> **Legend:** **wired** = reads `S.status` and renders with action where backend provides payload · **thin** = partial / legacy-only / buried · **missing** = not referenced in JS

> **2026-07-11 staleness note:** this doc is 2 weeks old relative to a lot of shipped UI work (v691 Kingdom Hub, v711–v713 village waves). Verified-stale so far (code-checked, not assumed): `claim_suggestion`/`market_suggestion`/`dungeon_suggestion`/`social_surface` are now all wired via `kingdom_hub.js` (with `test_kingdom_hub_v691_v1.py`); in the Phase 3 checklist below, "Marketplace with live offers" (`market.js` has a real fetch/create/accept offer flow), "Map filters" (`world.js` has 7 live filter types with counts), and "Incoming/outgoing attack timers in village overview" (`test_village_priority_alerts_v1.py` — incoming hostile-travel alert with computed ETA always ranks first) are also done. Other rows below (hero doll, culture points, gold/plus, battle simulator, building queue 2+, alliance forum) were **not** re-checked this pass — treat every row as a hypothesis to verify against code, not a fact, before planning work off it.

## Summary (honest)

| Metric | Before v9 wiring | After v9 wiring (this session) |
|--------|------------------|--------------------------------|
| Surfaces audited | 22 priority surfaces | 22 |
| **Wired** | ~11 (50%) | ~18 (82%) |
| **Thin** | ~10 (45%) | ~4 (18%) |
| **Missing** | ~1 (5%) | ~0 (0%) |

**User diagnosis confirmed:** backend truth existed; much of it lived only in Reports tab, legacy strips (off by default), or generic map buttons that ignored `target_deck.action` payloads.

---

## Surface audit table

| Surface | Backend fields | Frontend file(s) | Status | Travian equivalent | Priority |
|---------|----------------|------------------|--------|-------------------|----------|
| `villager_pool` | `total`, `alive`, `wounded`, `last_regen_tick` | `village.js` | **wired** (chip + field hint) | Workers on resource fields | P0 |
| `economy_pressure` | `[{kind, severity, summary, recommend}]` | `village.js`, `shell_rails.js` | **wired** (banner + inspector row) | “Build next” advisor | P0 |
| `retention_surface` | `daily`, `primary_cliffhanger`, `session_summary` | `attention.js`, `shell_rails.js` | **wired** (daily rail + cliff in incoming) | Daily quests / return hooks | P1 |
| `content_arc` | `title`, `next_act_tease` | `attention.js`, `shell_rails.js` | **wired** (story rail) | Campaign chapter banner | P2 |
| `midgame_surface` | `chips[{kind, label, hint, pinned}]` | `attention.js`, `shell_rails.js`, `reports.js` | **wired** | Late-game system unlocks | P1 |
| `governance_surface` | `visible`, `headline`, `chips`, `season_buff_vote` | `attention.js`, `shell_rails.js` | **wired** (rail chips + vote modal) | Senate / season vote | P2 |
| `alliance_season_surface` | `season_id`, `ticks_left`, `rank`, `alliance_join` | `shell_rails.js`, `coach.js`, `attention.js` | **wired** | Alliance + WW season strip | P1 |
| `target_deck` | `tile`, `action{api,payload}`, `action_kind`, `stakes`, `target_flavor` | `army.js`, `world.js`, `shell_rails.js`, `shell.js` | **wired** (`deckFlowAction` → exact POST) | Ranked raid/scout targets | P0 |
| `player_feed` | `[{kind, summary, status, combat_outcome, intel, tick}]` | `reports.js`, `shell_rails.js`, `app.js` | **wired** (reports + activity rail) | Reports + sidebar events | P0 |
| `travels` | `from_x/y`, `to_x/y`, `execute_tick`, `phase`, `troops` | `travel.js`, `world.js`, `shell_rails.js` | **wired** | Troop movements on map | P0 |
| `map_guidance` | `recommended_target{tile, action_kind, label_key}` | `world.js` | **wired** | Guide arrow to next tile | P0 |
| `salvage_shards` | shard counts map | `army.js` | **wired** | Craft materials | P1 |
| `craft_suggestion` / `salvage_suggestion` | action hints | `army.js`, `village.js` | **wired** | Forge / dismantle | P1 |
| `gear_by_role` / `unitgear` | role counts, fungible keys | `army.js` | **wired** | Gear on troops | P1 |
| `research_surface` | `tree`, `catalog`, `active_key`, `ticks_left`, `has_lab` | `village.js`, `research.js` | **wired** | Academy tech tree | P1 |
| `mafia_surface` | `branch_choices`, `active_ops`, `has_hq` | `shell_rails.js` | **wired** | (Aurion-only shadow ops) | P2 |
| `social_surface` | `rank`, `top_players`, `rival_nearby`, `alliance_tease` | `attention.js` | **thin** (legacy strip only when `useLegacyStrips`) | Leaderboard strip | P2 |
| `world_progress` | `tick`, `mode`, `last_tick_error` | `coach.js`, `shell.js` | **wired** (HUD banner + stall detect) | Server time / world clock | P0 |
| `last_rejected` | `id`, `command_type`, `reason`, `execute_tick` | `shell.js`, `api.js`, `travel.js`, `reports.js` | **wired** (poll toast + reports card) | Error toast on action | P0 |
| `quest_rail` | `label_key`, `progress`, `reward`, `next_preview` | `shell.js`, `quests.js`, `onboard_spotlight.js` | **wired** | Quest tracker | P0 |
| `player_flow` | `phase`, `available_actions`, `current_goal`, `world_progress` | `app.js`, `shell.js`, `shell_rails.js`, many | **wired** | Tutorial / next step | P0 |

### Additional status fields (not in original list)

| Surface | Status | Notes |
|---------|--------|-------|
| `claim_suggestion` | thin | Backend only; no dedicated UI chip |
| `market_suggestion` | thin | Midgame chip may link via `player_flow` |
| `dungeon_suggestion` | thin | Map POI hints partial |
| `sieges_view` | wired | Map + activity rail |
| `hero` | wired | Army tab + HUD portrait |
| `faction_id` | wired | Badges on village/map |
| `alliance` | wired | HUD badge |

---

## Phase 3 — Travian parity checklist (honest, post-v9)

What Travian Kingdoms shows that Aurion **still lacks or is thinner**:

| Travian feature | Aurion today | Gap |
|-----------------|--------------|-----|
| Per-field worker slider (assign N workers per crop/mine) | Pool total only (`alive`/`wounded`) | Backend has no per-field allocation; UI shows pool chip only |
| Marketplace with live offers | ~~`market_suggestion` backend~~ **`market.js` modal: fetch/create/accept offers** | ~~No market tab / order book UI~~ **DONE (verified 2026-07-11)** |
| Alliance forum + diplomacy + reinforcements | Season strip + join CTA | No alliance management panel |
| Hero equipment 6-slot paper doll | Gear role counts + craft chips | No visual equip slots on hero |
| Full troop send dialog (each unit type) | Militia-focused raid presets | Partial unit matrix |
| Incoming/outgoing attack timers in village overview | ~~Map march banner + rails~~ **village priority-alert strip: incoming hostile travel w/ computed ETA ranks first** | ~~No Travian-style rally point list in village center~~ **DONE for incoming timers (verified 2026-07-11); outgoing/rally-point list not re-checked** |
| Culture points / expansion slots | Territory via map claim | No CP meter |
| Gold / plus account / trader | Deferred P2E | Intentionally deferred |
| Battle simulator | None | Not built |
| Map filters (allies, enemies, oases) | ~~Terrain legend only~~ **`world.js`: 7 filter toggles (all/enemies/owned/npc/dungeon/oasis/fog) with live counts** | ~~No filter toggles~~ **DONE (verified 2026-07-11)** |
| Notification center (push-style) | Poll + toasts | No persistent notification drawer |
| Building queue slot 2+ (plus) | Single build queue in rail | Matches free Travian; premium slots N/A |

**Visual parity (v8):** Fields/interior toggle, illustrated fields, map textures — **on par or ahead** for static art. **Mechanical parity:** golden loop wired; mid/late systems visible in rails but not full Travian depth.

---

## Wiring contract (for tests)

JS must reference these `S.status` keys in canonical client:

`villager_pool`, `economy_pressure`, `target_deck`, `player_feed`, `travels`, `world_progress`, `deckFlowAction`, `feed-rail-item`, `economy-pressure-banner`, `villager-pool-chip`, `world-progress-banner`, `map-deck-action`, `deck-rail-action`

See `tests/test_backend_frontend_gap_v1.py`.
