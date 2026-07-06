# Command Inventory — Aurion 598
**Generated:** 2026-06-10  
**Source:** `game/mvp/commands.py` → `_COMMAND_SET_MUT`  
**Total commands:** 76

## D1 — Inventář příkazů

| Příkaz | Frekvence | Povinné klíče payload | Poznámka |
|--------|-----------|-----------------------|---------|
| ALCHEMY_COMBINE | multi | (none) | Hero/village scope; dva varianty |
| ALLIANCE_SPEND | multi | to_player_id, amount | Treasury → member village |
| ALLIANCE_WAR_ACCEPT | multi | war_id | Role-gated |
| ALLIANCE_WAR_DECLARE | multi | defender_tag, goal | Role-gated |
| ALLIANCE_WAR_SURRENDER | multi | war_id | Role-gated |
| ATTACK | multi | from_village_id, to_village_id, troops | Async PvP; emits battle_report + replay |
| BATTLE_START | multi | from_village_id, to_village_id, troops | Alias ATTACK, map-first PvP |
| BUILD | multi | village_id, building | MVP core |
| CAPTURE_TILE | multi | x, y | War-gated |
| CLAIM_DAILY_REWARD | multi | (none) | Daily loop v2; idempotent |
| CLAIM_NAME | multi | name | Unikátní, case-insensitive |
| CLAIM_REWARD | multi | quest_id | Quest reward |
| CLAIM_TILE | multi | x, y | Tile expansion |
| CLAIM_WEEKLY_REWARD | multi | (none) | Weekly rewards v1; idempotent |
| CONQUER_VILLAGE | multi | village_id | Po dobyté tile, war-gated |
| CRAFT_HERO_GEAR_FROM_SHARDS | multi | hero_id, rarity | Gear Law |
| CRAFT_ITEM | multi | hero_id, village_id, blueprint_key, materials | Vyžaduje workshop |
| CRAFT_UNIT_GEAR | multi | village_id, blueprint_id, quantity | Unit gear |
| CRAFT_UNIT_WEAPON | multi | village_id, blueprint_id, quantity | Unit weapon |
| DAO_PROPOSE | multi | type | DAO governance; verzovaný payload |
| DAO_VOTE | multi | proposal_id, vote | vote ∈ {yes,no} |
| DEV_RESET_HERO | multi | (none) | DEV-only; idempotent |
| DUNGEON_CHOOSE | multi | dungeon_id, choice_id | Legacy text-based dungeon |
| DUNGEON_ENTER | multi | hero_id, x, y, village_id, squad | MVP: x/y surface; back-compat dungeon_id+hero_id |
| DUNGEON_RAID | multi | x, y, troops, choice | 3 místnosti, combat encounters |
| DUNGEON_START | multi | (none) | Alias EXPEDITION_START (legacy) |
| ENCHANT_ITEM | multi | hero_id, item_id | Catalyst salvage |
| EQUIP_GEAR | multi | item_id, slot | Stash → slot (head/body/weapon) |
| EQUIP_VILLAGERS | multi | village_id, unitgear_id, count | Unitgear → units |
| EXPEDITION | multi | (none) | PvE; deterministic výsledek |
| EXPEDITION_CHOOSE | multi | expedition_id, choice_id | A/B/C výběr |
| EXPEDITION_CLAIM | multi | expedition_id | UI convenience; idempotent |
| EXPEDITION_SEND | multi | hero_id, from_village_id, expedition_key | Travel job → expedice |
| EXPEDITION_START | multi | expedition_id | Spustí po ARRIVED |
| FOUND_VILLAGE | **once** | (none) | MVP onboarding; jeden hráč = jedna vesnice |
| GEAR_TRANSFORM | multi | hero_id, village_id, gear_key, from_unit, to_unit, count | GDD gear transform |
| HERO_ALLOCATE_STATS | multi | alloc | Stat points |
| HERO_BUY_PERK | multi | perk_key | Level/class/budget gate |
| HERO_CAST_SPELL | multi | hero_id, spell_key | Mimo bitvu |
| HERO_CREATE | multi | (none) | 1 hero/hráč; idempotent |
| HERO_EQUIP_ITEM | multi | hero_id, item_id, slot | Inventory → slot |
| HERO_MARKET_BUY | multi | offer_id | GOLD sink |
| HERO_MARKET_LIST | multi | item_id, price_gold | HERO_GEAR → market |
| HERO_PERK_SPEND | multi | (none) | Tx-idempotent; dva payload tvary |
| HERO_REST | multi | ticks | Redukce fatigué |
| HERO_SET_CLASS | multi | class | Alpha/debug |
| HERO_SET_SPELL_LOADOUT | multi | hero_id, loadout | Subset spellbooku |
| HERO_UNEQUIP_SLOT | multi | hero_id, slot | Slot → stash |
| MAFIA_EXTORT | multi | target_village_id | Vyžaduje mafia_hq |
| MAFIA_INFILTRATE | multi | target_village_id | Vyžaduje mafia_hq |
| MAFIA_SABOTAGE | multi | target_village_id | Vyžaduje mafia_hq |
| REGISTER | **once** | nickname, village_name, x, y | Travian-like registrace |
| RESEARCH_BOOK_APPLY | multi | book_id | Anti-uniform build |
| RESEARCH_CLAIM | multi | tech_id | Playerská akce po dokončení |
| RESEARCH_START | multi | tech_id | Výzkum v research.json |
| RESETTLE_VILLAGE | multi | village_id | Po resettle delay |
| SALVAGE_ITEM | multi | hero_id, item_id | Gear → shardy |
| SCAN_AREA | multi | x, y, radius | Fog-of-war; stojí zdroje |
| SCOUT_SEND | multi | to_x, to_y | Průzkum + report |
| SET_DEFAULT_DEFENSE_TACTIC | multi | tactic | tactic='' = clear |
| SHOP_PURCHASE | multi | item_id | Off-chain cosmetic receipt |
| SIEGE_BREACH | multi | siege_id | Attacker; wall -1 |
| SIEGE_CANCEL | multi | siege_id | Participant cancel |
| SIEGE_REINFORCE | multi | siege_id, add_ticks | Defender; cap via max_extra_ticks |
| SIEGE_START | multi | defender_village_id | Siege_enabled gate |
| SORTIE | multi | siege_id, troops | Defender breaks siege |
| SPELL_CAST | multi | hero_id, village_id, spell_key | GDD spell; resource grant |
| SPELL_SCROLL_USE | multi | scroll_key | Scroll → spell; tx-idempotent |
| TECH_NOTE_USE | multi | tech_id | Note → tech; tx-idempotent |
| TRAIN | multi | village_id, unit, count | MVP core; count > 0 |
| TRAVEL_START | multi | to_x, to_y | SSOT pohyb; updates x/y on arrival |
| UNEQUIP_GEAR | multi | slot | Slot → stash |
| VILLAGER_ALLOCATE | multi | village_id, alloc | Travian-like worker allokace |
| VILLAGE_BUILD_START | multi | village_id, building | Canonical build queue |
| VILLAGE_UPGRADE_START | multi | village_id, building_id | Upgrade queue |
| WAR_ACCEPT | multi | war_id | Defender → status active |
| WAR_DECLARE | multi | defender_id, goal | war → wars.json |
| WAR_SURRENDER | multi | war_id | Participant surrender |

## D2 — State read/write mapa (zkrácená — klíčové commandy)

| Příkaz | State READ | State WRITE |
|--------|-----------|-------------|
| FOUND_VILLAGE | players, world.tick, map | villages.json, players.json |
| BUILD | villages, world.tick | villages (build_queue) |
| TRAIN | villages, resources | villages (train_queue) |
| ATTACK | players, villages, troops | commands.jsonl → events (battle) |
| DUNGEON_ENTER | players.x/y, dungeons, map POI | dungeons.json (run) |
| DAO_PROPOSE | world.dao, players | world.dao.proposals |
| DAO_VOTE | world.dao.proposals | world.dao.proposals.votes |
| RESEARCH_START | players.research | research.json |
| TRAVEL_START | players.x/y, map | travel_jobs.json, players.x/y (on arrival) |
| EXPEDITION_SEND | players, hero, map | travel_jobs.json |

## Kontrakt pro nové commandy (D3)

Každý nový command musí mít:
1. Záznam v `_COMMAND_SET_MUT` v `game/mvp/commands.py` s `CommandSpec`
2. Záznám v tomto souboru (D1+D2 sekce)
3. Izolovaný helper v `game/mvp/<domain>_<name>.py` — NIKDY přímo do `apply_command`
4. Minimálně 1 test: `tests/test_<command_name>_v1.py`
5. Payload schema v `CommandSpec.required_payload_keys` + `CommandSpec.notes`

```python
# Vzor pro nový command handler
# game/mvp/my_new_command.py
from typing import Any, Dict

def apply_my_new_command(world: dict, players: dict, villages: dict, 
                          payload: Dict[str, Any]) -> Dict[str, Any]:
    """Isolated helper — tested independently, then called from apply_command."""
    <další položky vynechány>
    return {"ok": True, "tick": world["tick"]}

# V apply_command (game/mvp/tick_runner.py) — jen 2 řádky:
# if ctype == "MY_NEW_COMMAND":
#     return _ret(apply_my_new_command(world, players, villages, payload))
```
