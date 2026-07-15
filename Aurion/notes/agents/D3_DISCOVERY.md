<!-- MIRROR — auto-copied from .agents/fable/D3_DISCOVERY.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/D3_DISCOVERY.md (gitignored) -->

# D3 DISCOVERY — Squad Gear Authority Map (Phase A)

## 1. Canonical command chain (already exists, production)

```
REGISTER                          -> starter kit: bp/unit_spear_t1 x1 + unitgear/spear_t1 x5
                                     (tick_runner ~6668, items.json via add_items)
CRAFT_UNIT_GEAR {village_id, blueprint_id, quantity}
                                  -> blueprint = permanent per-player unlock (first craft consumes 1 bp)
                                  -> village resources per game/content/crafting/unitgear_recipes_v1.json
                                  -> mints fungible unitgear/<unit_id> into items.json
                                  -> Gear Law SQUAD_GEAR gates enforced (blueprint_required,
                                     rarity/rng forbidden) at tick_runner ~5532
EQUIP_VILLAGERS {village_id, unitgear_id, count}
                                  -> consumes unitgear from items.json (spend_items)
                                  -> villages.json[vid].militia_gear[unitgear_id] += count
                                  -> unit identity from game/content/units/units_v1.json
                                     (unitgear_id -> unit_id, role, base_stats_milli)
                                  -> power cap = 10000 + 5000*barracks_lvl
DUNGEON_RAID {x,y,troops,choice,from_village_id}
                                  -> battle_v1 auto-merges the attacker village's WHOLE
                                     militia_gear into the stack (_norm_troops, ~battle_v1:288)
                                  -> STATS for unitgear units derived from base_stats_milli:
                                     atk=(attack_milli+500)//1000, def likewise, hp=10 (~battle_v1:272)
                                  -> unitgear losses written back to village militia_gear
                                     (dungeon_raid loss block) => SURVIVORS PERSIST AND ARE REUSABLE
```
PvP path (`raids.py build_stack_unit_counts`) reads militia_gear the same way (defender stacks).

## 2. Canonical persistence

| store | owns |
|---|---|
| items.json players.<pid>.fungible | unitgear/<id> counts (unequipped squad gear), bp/* unlock source |
| items.json players.<pid>.unlocked_blueprints | permanent craft rights |
| villages.json <vid>.militia_gear | EQUIPPED squad state (unit counts by unitgear id) — the squad |
| villages.json <vid>.troops | base units (militia/archer/scout) |
| villager_pools.json | alive/wounded villager mirror (units ARE villagers; regen) |
| game/content/units/units_v1.json | unit identity/role/base_stats_milli (attack/defense/speed/power/upkeep) |
| game/content/crafting/unitgear_recipes_v1.json | craft costs |
| game/content/gear/gear_roles_v1.json | role labels (gear_role_surface_v1 projection) |
| reports/battle_*.json | dungeon battle truth (already carries D2 hero gear_bonus) |

## 3. Authority boundaries

- Squad gear identity: items.json fungible (unequipped) + villages.json militia_gear (equipped).
  Equip is a TRANSFER (spend_items -> militia_gear), never a copy. No duplicate records.
- Battle already reads unit gear (militia_gear) — dungeon AND PvP. No new battle wiring needed.
- Losses are authoritative: dungeon_raid subtracts unitgear losses from militia_gear.
- Salvage of SQUAD_GEAR is intentionally FORBIDDEN by Gear Law
  (gear_law_squad_salvage_forbidden; test_salvage_inventory_json_squad_reject_v1). KEEP FORBIDDEN.
  Mission step "salvaged or reused" resolves to REUSED (survivors stay equipped units).
- EQUIP_VILLAGERS does NOT decrement villagers (comment marks it optional). Villager pool is a
  read-only truth mirror. D3 treats militia_gear units as the equipped villagers; no change.

## 4. Formulas (single truth to extract)

- Unit base stats: units_v1 base_stats_milli. Battle stats: atk=(attack_milli+500)//1000,
  def=(defense_milli+500)//1000, hp=10 (battle_v1 inline).
- Stack normalization: troops(militia/archer/scout) + militia_gear -> unit_id counts
  (battle_v1._norm_troops inline).
- There is NO preview surface today; status has unitgear_owned + gear_by_role only;
  status.village LACKS militia_gear (UI reads it defensively, always absent).

## 5. Duplicate / legacy / disconnected paths

| path | verdict |
|---|---|
| CRAFT_UNIT_WEAPON -> unit_weapon/<hash> | ORPHAN: no consumer anywhere. D3 must not build on it. |
| GEAR_TRANSFORM (hero gear -> troop conversion) | legacy GDD path, no frontend; out of D3 scope |
| squads_cli.py | CLI helper, not authority |
| army.js unitGearBadgesHtml/squadGearRolesHtml | display-only role chips; no workshop/equip UI |
| EQUIP_GEAR / hero gear (D2) | separate HERO_GEAR authority — untouched by D3 |

## 6. Smallest viable D3 bridge (no new mechanics)

Missing pieces are projection + report explanation + UI + gates ONLY:

1. Shared truth helper `game/mvp/squad_combat_v1.py`:
   `unit_battle_stats()`, `normalize_stack()`, `compute_squad_combat_snapshot()` — extracted from
   battle_v1's inline STATS/_norm_troops; battle_v1 delegates to it (byte-identical math).
2. Read-only projection `game/gear/squad_gear_projection_v1.py` -> schema
   `squad_gear_projection_v1` (villagers, available_gear, loadout preview via the SAME helper).
   Player-scoped; no foreign leakage. Exposed through status block `squad_gear`
   (+ village.militia_gear added to status village block).
3. Dungeon battle report: additive `squad` block (composition, gear identities/labels,
   gear atk/def delta from helper, losses, survivors).
4. Army tab section "Squad workshop" (`aurion_web/js/squad_workshop.js`, delegated handlers,
   textContent-only): kit picker -> server preview delta -> CTA EQUIP_VILLAGERS -> squad
   readiness -> map CTA -> post-battle report line.
5. Gates: tools/d3_squad_gear_gate_v1.py + tests (authority, parity, vertical slice).

Loadout mapping decision (documented, no new mechanics): the authoritative equipment unit is the
unitgear KIT (one item = a villager's full weapon+armor loadout, role from units_v1). The
projection's loadout.weapon/loadout.armor expose the SAME kit's attack and defense contributions
(weapon=attack aspect, armor=defense aspect); UI presents kit selection with both deltas. No
dual-slot unit mechanic is invented; no second item record is created.

## 7. Exact files proposed for modification

- NEW game/mvp/squad_combat_v1.py
- game/mvp/battle_v1.py (delegate STATS/_norm_troops to helper; no math change)
- NEW game/gear/squad_gear_projection_v1.py
- game/mvp/status_cli.py (status blocks: squad_gear + village.militia_gear; small hunks)
- game/mvp/dungeon_raid.py (additive report `squad` block)
- NEW aurion_web/js/squad_workshop.js ; army.js hook line; play.html include;
  i18n en.js/cs.js additive keys
- NEW tools/d3_squad_gear_gate_v1.py
- NEW tests/test_squad_gear_projection_v1.py, tests/test_squad_combat_parity_v1.py,
  tests/test_d3_squad_gear_vertical_slice_v1.py

## 8. Explicit no-new-mechanics decisions

- No unequip/return command (does not exist; not required by the loop — survivors stay usable).
- No squad-gear salvage (law-forbidden; unchanged).
- No durability, no procedural items, no second battle engine, no unit_weapon revival.
- Villager decrement stays disabled (existing production behavior).
- First combat path: DUNGEON_RAID (battle already consumes squad state).
