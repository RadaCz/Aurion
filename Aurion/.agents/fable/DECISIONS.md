# DECISIONS

## C8 (compact, closed)

- TRAIN `affordable_amount` atomic (0 or 5); queue limit from ruleset; `train_disabled_reason` stays in defense_rules_v1 (parity-test-guarded debt); `_max_affordable` unused (cleanup debt); defense UI single module defense_decision.js, server-computed; i18n reports.* not rewritten in defense commits; retaliation recovery reads full JSONL (authoritative) vs bounded tail (UI evidence only).

## D1A — Expedition command authority map

| command | payload | handler | state | events | reward | frontend | status |
|---|---|---|---|---|---|---|---|
| EXPEDITION_SEND | hero_id, expedition_key, from_village_id | tick_runner:9544 → game/alpha/expeditions.apply_expedition_send | expeditions.json (SENT, arrive_tick) | audit jsonl | — | expedition.js:164 | **canonical** |
| (arrival) | — | tick_runner:10673 `_advance_alpha_expeditions` | SENT→ARRIVED | EXPEDITION_ARRIVED (once) | — | banner | **canonical** |
| EXPEDITION_START | expedition_id | tick_runner:7789 → apply_expedition_start | IN_PROGRESS, current_step_id | audit | — | expedition.js:184 | **canonical** |
| EXPEDITION_START | dd_mode:true | tick_runner:7778 → expedition_dd_v1.dd_start_run | dd runs | EXPEDITION_DD_STARTED | — | none (tests/release_gate) | adapter/experimental |
| EXPEDITION_START | x,y session | tick_runner:7798+ (players.json expedition session, expeditions_v1.json nodes) | players.json | session events | — | none | legacy |
| EXPEDITION_CHOOSE | expedition_id, choice_id | tick_runner:8030 → apply_expedition_choose | steps; final: hero xp/fatigue/level, village loot, mint drops | audit; report expedition_<id>.json + replay | resources, book/basic, key/dungeon_t* via key_drop_table, boss bp | expedition.js:204 | **canonical** |
| EXPEDITION_CLAIM | expedition_id | tick_runner:2800 | expeditions.json claimed=true (idempotent) | — | none (ack only; mint happens at final CHOOSE) | expedition.js:227 | **canonical** |
| EXPEDITION | {} | tick_runner:9450 → mvp/pve.expedition_outcome | one-shot resources | — | resources | none | legacy |
| DUNGEON_START | alias | tick_runner:10370 → expedition_engine.start_run (world.expedition_runs) | world doc | — | — | none | legacy |
| expeditions_dd_v1.py, pve_expedition_mvp_v1.py | — | NOT imported by tick_runner/service | — | — | — | none | orphan/legacy |
| DUNGEON_ENTER | hero,x,y,village,squad | tick_runner:9770 → game/alpha/dungeons | dungeons.json | — | equipment_stub → hero.inventory (alpha) | none | legacy/alpha |
| DUNGEON_RAID | x,y,troops,choice,from_village_id | tick_runner:10121 → game/mvp/dungeon_raid.apply_dungeon_raid | dungeon_runs.json; 3 rooms; battle_v1 | battle/dungeon events | **HERO_GEAR** (rarity+rng_stats, source dungeon_clear) → inventory.json; resources; keys tier≥3 gate | combat.js:796 | **canonical gear source** |

Gates: dungeon requires world_config `dungeon.run_enabled` (default False; serve tools set True). Tier≥3 key: legacy inventory.json `dungeon_key` item, or items.json `key/dungeon_t*` when `pve.require_dungeon_key`. Tier 1–2: no key.

## D1A — Equip/salvage authority map

| command | handler | inventory surface | projection changed | frontend | status |
|---|---|---|---|---|---|
| HERO_EQUIP_ITEM / HERO_UNEQUIP_SLOT | tick_runner:3428/3476 → game/alpha/heroes | hero.inventory in heroes.json; defs game/content/items/gear_v1.json | hero.modifiers_milli (recomputed) | none | canonical for heroes.json surface; **disconnected from dungeon/craft gear** |
| EQUIP_GEAR / UNEQUIP_GEAR | tick_runner:10197/10259 | inventory.json equipped{head,body,weapon} | status projection only (status_cli inventory.equipped); no combat effect; locked when world.strict unless params.allow_gear_equip (strict default False) | none | canonical for inventory.json surface (KROK 102.3) |
| SALVAGE_ITEM | tick_runner:4087 | dual: hero.inventory then inventory.json | burns item once; mints hero.rarity_shards once; tx-idempotent via hero.salvage_results; Gear Law SSOT; equipped/owner/duplicate rejects | /api/game/quick/salvage_suggested (player_flow) | **canonical** |
| CRAFT_HERO_GEAR_FROM_SHARDS | tick_runner:4368 | burns rarity_shards (contract need) → mints deterministic gear into inventory.json | rarity_shards, inventory.json | /api/game/quick/craft_shard_suggested | **canonical** |
| CRAFT_UNIT_GEAR / CRAFT_UNIT_WEAPON | tick_runner:5166+ | items.json fungible unitgear (blueprint) | items counts | none | canonical squad-gear craft |
| EQUIP_VILLAGERS | tick_runner:5311 | consumes villagers + unitgear → village units | village troops (authoritative combat) | none | canonical squad loop |
| HERO_MARKET_LIST/BUY/CANCEL | hero_market_mvp_v1 | inventory.json (escrow) | — | none | canonical HERO_GEAR market |

**Demo hook (D2 must not use):** `/api/game/quick/salvage_suggested` calls `ensure_demo_salvage_item` (salvage_suggestion_v1.py:87) which **injects** a fake `helmet_common` if the player has nothing salvageable.

## D1B — Gear Law truth (game/contracts/game_gear_law_contract_v1.json)

HERO_GEAR: source = DUNGEON_RAID clear drops + CRAFT_HERO_GEAR_FROM_SHARDS + market buy; owner = inventory.json items[].owner_id; equip = EQUIP_GEAR (inventory surface) — HERO_EQUIP_ITEM only for heroes.json-surface items; salvage allowed (yield map common→uncommon_shard×2 … mythic→mythic_essence); shard recipe 10–20 per token → random same-rarity item; market eligible (HERO_MARKET_*).

SQUAD_GEAR: source = CRAFT_UNIT_GEAR/WEAPON from blueprints (blueprint_required=true); no rarity, no rng_stats; equip-to-army = EQUIP_VILLAGERS (creates units → combat effect via village troops); **salvage forbidden** (`gear_law_squad_salvage_forbidden`); market: not eligible via hero market (HERO_GEAR only).

**Verdict:** first product loop uses HERO_GEAR for equip/salvage; SQUAD_GEAR is a separate army loop and stays salvage-forbidden. No Gear Law changes.

## D1 — Canonical depth loop shape (product)

Expedition (SEND→ARRIVED→START→CHOOSE…→final CHOOSE mints xp/resources/keys→CLAIM ack) does **not** mint HERO_GEAR. HERO_GEAR enters via DUNGEON_RAID clears (tier 1 needs no key; expedition keys feed tier≥3). Salvage/craft close the loop. Known depth gaps (honest): gear rng_stats feed **no** combat formula (battle_v1 equipment_modifiers_milli hardcoded identity 1000); EQUIP_GEAR changes loadout projection only; expedition value delta = hero xp/level→str (feeds expedition roll DCs) + resources + keys.
