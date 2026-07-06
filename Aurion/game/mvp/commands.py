from __future__ import annotations
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Dict, Optional, Tuple

@dataclass(frozen=True)
class CommandSpec:
    type: str
    required_payload_keys: Tuple[str, ...]
    notes: str
    allowed_once_per_player: bool = False

# Locked MVP command set (single source of truth)
_COMMAND_SET_MUT: Dict[str, CommandSpec] = {
    "REGISTER": CommandSpec(
        type="REGISTER",
        required_payload_keys=["nickname", "village_name", "x", "y"],
        notes="Register a new player and spawn the first village (Travian-like). Applied by tick for audit/proof.",
        allowed_once_per_player=True,
    ),

    # -------------------------
    # Player profile (truth via command log)
    # -------------------------
    "CLAIM_NAME": CommandSpec(
        type="CLAIM_NAME",
        required_payload_keys=["name"],
        notes="Claim/rename player display name. Enforced unique (case-insensitive) at apply-time.",
    ),
    "SET_DEFAULT_DEFENSE_TACTIC": CommandSpec(
        type="SET_DEFAULT_DEFENSE_TACTIC",
        required_payload_keys=["tactic"],
        notes="Set or clear player's default defense tactic (MAX BATTLE v1). Use tactic='' to clear.",
    ),

    # -------------------------
    # UX / DEV helpers (truth must still be mutated only by tick)
    # -------------------------
    "EXPEDITION_CLAIM": CommandSpec(
        type="EXPEDITION_CLAIM",
        required_payload_keys=["expedition_id"],
        notes="Mark a RESOLVED expedition as claimed (UI convenience). Applied by tick; idempotent.",
    ),
    "DEV_RESET_HERO": CommandSpec(
        type="DEV_RESET_HERO",
        required_payload_keys=[],
        notes="DEV-only: remove player's hero record (alpha reset). Applied by tick; idempotent.",
    ),
    "FOUND_VILLAGE": CommandSpec(
        type="FOUND_VILLAGE",
        required_payload_keys=[],
        notes="Creates a village for the player. Engine enforces one village per player (MVP).",
        allowed_once_per_player=True,
    ),
"TRAVEL_START": CommandSpec(
    type="TRAVEL_START",
    required_payload_keys=["to_x", "to_y"],
    notes="Player-facing movement SSOT. Creates a travel job and later updates players[pid].x/y on arrival (tick-driven).",
),
    "BUILD": CommandSpec(
        type="BUILD",
        required_payload_keys=["village_id", "building"],
        notes="Enqueue building. Optional level may exist but is ignored in MVP.",
    ),

    "VILLAGE_BUILD_START": CommandSpec(
        type="VILLAGE_BUILD_START",
        required_payload_keys=["village_id", "building"],
        notes="Canonical Travian-like building queue: start immediately if idle, otherwise enqueue.",
    ),
    "VILLAGE_UPGRADE_START": CommandSpec(
        type="VILLAGE_UPGRADE_START",
        required_payload_keys=["village_id", "building_id"],
        notes="Travian-like village upgrade loop: enqueue a single active upgrade job per village. Data-driven duration+cost (contract).",
    ),
    "TRAIN": CommandSpec(
        type="TRAIN",
        required_payload_keys=["village_id", "unit", "count"],
        notes="Enqueue training. count must be positive int.",
    ),
    "ATTACK": CommandSpec(
        type="ATTACK",
        required_payload_keys=["from_village_id", "to_village_id", "troops"],
        notes="Schedule travel + battle resolve. troops is dict unit->count.",
    ),

    "BATTLE_START": CommandSpec(
        type="BATTLE_START",
        required_payload_keys=["from_village_id", "to_village_id", "troops"],
        notes="Alias of ATTACK for map-first PvP CTA. Supports tactics_attacker/tactics_defender.",
    ),

    # -------------------------
    # Wars (Sprint F)
    # -------------------------
    "WAR_DECLARE": CommandSpec(
        type="WAR_DECLARE",
        required_payload_keys=["defender_id", "goal"],
        notes="Declare war against defender_id with a goal. Creates wars.json entry.",
    ),
    "WAR_ACCEPT": CommandSpec(
        type="WAR_ACCEPT",
        required_payload_keys=["war_id"],
        notes="Defender accepts a declared war -> status active.",
    ),
    "WAR_SURRENDER": CommandSpec(
        type="WAR_SURRENDER",
        required_payload_keys=["war_id"],
        notes="Participant surrenders -> war ended.",
    ),

    # -------------------------
    # Sieges (Sprint G)
    # -------------------------
    "SIEGE_START": CommandSpec(
        type="SIEGE_START",
        required_payload_keys=["defender_village_id"],
        notes="Start a multi-tick siege against defender_village_id (requires siege_enabled).",
    ),
    "SIEGE_REINFORCE": CommandSpec(
        type="SIEGE_REINFORCE",
        required_payload_keys=["siege_id", "add_ticks"],
        notes="Defender reinforces a siege by increasing required ticks (cap via siege_max_extra_ticks).",
    ),
    "SIEGE_BREACH": CommandSpec(
        type="SIEGE_BREACH",
        required_payload_keys=["siege_id"],
        notes="Attacker breaches a READY siege; reduces wall by 1 and ends the siege.",
    ),
    "SIEGE_CANCEL": CommandSpec(
        type="SIEGE_CANCEL",
        required_payload_keys=["siege_id"],
        notes="Cancel an active siege (participants only).",
    ),

    "SORTIE": CommandSpec(
        type="SORTIE",
        required_payload_keys=["siege_id", "troops"],
        notes="Defender attacks out of a siege to break it (battle resolve + replay). Requires siege_enabled.",
    ),

    "VILLAGER_ALLOCATE": CommandSpec(
        type="VILLAGER_ALLOCATE",
        required_payload_keys=["village_id", "alloc"],
        notes="Set Travian-like villager worker allocation. Payload: {village_id, alloc{wood,clay,iron,food} in percent or milli}. Applied by tick; deterministic. Requires villagers.enabled.",
    ),

    "CLAIM_TILE": CommandSpec(
        type="CLAIM_TILE",
        required_payload_keys=["x", "y"],
        notes="Claim a map tile next to your village or existing claim (MVP).",
    ),
    "CAPTURE_TILE": CommandSpec(
        type="CAPTURE_TILE",
        required_payload_keys=["x", "y"],
        notes="Capture an already-claimed tile from another player during an active capture_tile war.",
    ),
    "CONQUER_VILLAGE": CommandSpec(
        type="CONQUER_VILLAGE",
        required_payload_keys=["village_id"],
        notes="Conquer a village during an active war after owning its tile (Travian-like conquest v1).",
    ),
    "RESETTLE_VILLAGE": CommandSpec(
        type="RESETTLE_VILLAGE",
        required_payload_keys=["village_id"],
        notes="Resettle a ruined village you control the tile for after the resettle delay (Travian-like conquest v1).",
    ),
    "CLAIM_REWARD": CommandSpec(
        type="CLAIM_REWARD",
        required_payload_keys=["quest_id"],
        notes="Claim a completed quest reward (MVP).",
    ),
    "CLAIM_DAILY_REWARD": CommandSpec(
        type="CLAIM_DAILY_REWARD",
        required_payload_keys=[],
        notes="Claim daily reward if all daily quests are completed (Daily Loop v2). Applied by tick; idempotent via daily_rewards.json.",
    ),
    "CLAIM_WEEKLY_REWARD": CommandSpec(
        type="CLAIM_WEEKLY_REWARD",
        required_payload_keys=[],
        notes="Claim weekly reward (Weekly Rewards v1). Applied by tick; idempotent via weekly_rewards.json.",
    ),
    "DAO_PROPOSE": CommandSpec(
        type="DAO_PROPOSE",
        required_payload_keys=["type"],
        notes="Create a DAO proposal. Payload may contain inline {type,payload} or {proposal:{...}}.",
    ),
    "DAO_VOTE": CommandSpec(
        type="DAO_VOTE",
        required_payload_keys=["proposal_id", "vote"],
        notes="Vote on an active proposal: vote in {yes,no}.",
    ),
    "SHOP_PURCHASE": CommandSpec(
        type="SHOP_PURCHASE",
        required_payload_keys=["item_id"],
        notes="Record an off-chain cosmetic purchase receipt in the ledger. Payload: {item_id, qty?}.",
    ),

    # -------------------------
    # Alliances: governance + shared treasury (WORLD)
    # -------------------------
    "ALLIANCE_SPEND": CommandSpec(
        type="ALLIANCE_SPEND",
        required_payload_keys=["to_player_id", "amount"],
        notes="Spend shared alliance treasury to fund a member's village. Payload: {to_player_id, amount{wood,clay,iron,food}, memo?}. Role-gated; applied by tick; deterministic; idempotent via command id.",
    ),

    # Alliance wars (v1): tag-level wars (used by market embargo/tax and season meta).
    "ALLIANCE_WAR_DECLARE": CommandSpec(
        type="ALLIANCE_WAR_DECLARE",
        required_payload_keys=["defender_tag", "goal"],
        notes="Declare a war between two alliances (tags). Payload: {defender_tag, goal}. Applied by tick; deterministic; role-gated to leader/officer.",
    ),
    "ALLIANCE_WAR_ACCEPT": CommandSpec(
        type="ALLIANCE_WAR_ACCEPT",
        required_payload_keys=["war_id"],
        notes="Accept an alliance war as defender alliance. Payload: {war_id}. Applied by tick; deterministic; role-gated.",
    ),
    "ALLIANCE_WAR_SURRENDER": CommandSpec(
        type="ALLIANCE_WAR_SURRENDER",
        required_payload_keys=["war_id"],
        notes="Surrender an alliance war as participant alliance. Payload: {war_id}. Applied by tick; deterministic; role-gated.",
    ),
    "EXPEDITION": CommandSpec(
        type="EXPEDITION",
        required_payload_keys=[],
        notes="PvE expedition: deterministic outcome (no RNG) based on player_id+epoch_id+tick.",
    ),

    # Travian-like 2-step expeditions (travel -> arrive -> start -> choose -> resolve)
    "EXPEDITION_SEND": CommandSpec(
        type="EXPEDITION_SEND",
        required_payload_keys=["hero_id", "from_village_id", "expedition_key"],
        notes="Create a travel job for an expedition mission (arrives after deterministic travel ticks).",
    ),
    "EXPEDITION_START": CommandSpec(
        type="EXPEDITION_START",
        required_payload_keys=["expedition_id"],
        notes="Start an expedition run, only when its job is ARRIVED.",
    ),
    "EXPEDITION_CHOOSE": CommandSpec(
        type="EXPEDITION_CHOOSE",
        required_payload_keys=["expedition_id", "choice_id"],
        notes="Choose A/B/C for an active expedition run.",
    ),

    # Movement (no combat): scout a map tile with travel time.
    "SCOUT_SEND": CommandSpec(
        type="SCOUT_SEND",
        required_payload_keys=["to_x", "to_y"],
        notes="Send a scout to a map tile; resolves after travel time with a report.",
    ),

    # -------------------------
    # ALPHA (post-MVP): Heroes
    # -------------------------
    "HERO_CREATE": CommandSpec(
        type="HERO_CREATE",
        required_payload_keys=[],
        notes="Create the player's hero (idempotent, 1 per player). Payload may include {class}.",
    ),
    "HERO_SET_CLASS": CommandSpec(
        type="HERO_SET_CLASS",
        required_payload_keys=["class"],
        notes="Change hero class label (alpha/debug).",
    ),
    "HERO_REST": CommandSpec(
        type="HERO_REST",
        required_payload_keys=["ticks"],
        notes="Spend rest ticks to reduce hero fatigue (alpha/debug).",
    ),
    "HERO_ALLOCATE_STATS": CommandSpec(
        type="HERO_ALLOCATE_STATS",
        required_payload_keys=["alloc"],
        notes="Allocate hero stat points. Payload: {hero_id?, alloc:{str?,dex?,int?,vit?}}. Deterministic; cannot exceed unspent points.",
    ),

    "HERO_SET_SPELL_LOADOUT": CommandSpec(
        type="HERO_SET_SPELL_LOADOUT",
        required_payload_keys=["hero_id", "loadout"],
        notes="Set hero spell loadout (subset of spellbook). Payload: {hero_id, loadout:[spell_key,...]}. Deterministic: duplicates removed, stable order, max 3.",
    ),

    "HERO_BUY_PERK": CommandSpec(
        type="HERO_BUY_PERK",
        required_payload_keys=["perk_key"],
        notes="Buy a hero perk (alpha). Payload: {perk_key}. Deterministic; enforces level/class/points budget. Perks are defined in game/content/heroes/perks_v1.json.",
    ),

    "HERO_PERK_SPEND": CommandSpec(
        type="HERO_PERK_SPEND",
        required_payload_keys=[],
        notes=(
            "Spend hero perk points (tx-idempotent). Two payload shapes are accepted: "
            "(1) legacy buy-perk: {perk_key} (same as HERO_BUY_PERK, writes report), "
            "(2) rank spend: {perk_id, points} where points>0 increases hero.perk_ranks[perk_id] and consumes perk points. "
            "Produces hero_perk_spend_<tx>.json report keyed by client_request_id."
        ),
    ),

    "HERO_CAST_SPELL": CommandSpec(
        type="HERO_CAST_SPELL",
        required_payload_keys=["hero_id", "spell_key"],
        notes="Cast a learned spell (outside battle). Payload: {hero_id, spell_key, target_village_id?}. Deterministic: enforces spellbook/loadout + scroll + cooldown.",
    ),

    "SPELL_SCROLL_USE": CommandSpec(
        type="SPELL_SCROLL_USE",
        required_payload_keys=["scroll_key"],
        notes="Consume a scroll from hero inventory to learn its spell (tx-idempotent). Payload: {hero_id?, scroll_key}. Writes scroll_used_<tx>.json.",
    ),

    "TECH_NOTE_USE": CommandSpec(
        type="TECH_NOTE_USE",
        required_payload_keys=["tech_id"],
        notes="Consume a tech note from hero inventory to unlock account tech (tx-idempotent). Payload: {hero_id?, tech_id}. Writes tech_unlocked_<tx>.json.",
    ),

    "HERO_EQUIP_ITEM": CommandSpec(
        type="HERO_EQUIP_ITEM",
        required_payload_keys=["hero_id", "item_id", "slot"],
        notes="Equip an equipment item from hero inventory into a slot. Payload: {hero_id,item_id,slot}. Deterministic; fixed affixes from game/content/items/gear_v1.json.",
    ),

    "HERO_UNEQUIP_SLOT": CommandSpec(
        type="HERO_UNEQUIP_SLOT",
        required_payload_keys=["hero_id", "slot"],
        notes="Unequip an item from a hero slot. Payload: {hero_id,slot}. Deterministic; recomputes modifiers.",
    ),

    "RESEARCH_START": CommandSpec(
        type="RESEARCH_START",
        required_payload_keys=["tech_id"],
        notes="Start account-level research (alpha). Stores in workdir/research.json; completes after deterministic duration.",
    ),

    "RESEARCH_CLAIM": CommandSpec(
        type="RESEARCH_CLAIM",
        required_payload_keys=["tech_id"],
        notes="Claim a completed research tech (player-facing). Writes report and marks as claimed. Payload: {tech_id}.",
    ),

    "MAFIA_EXTORT": CommandSpec(
        type="MAFIA_EXTORT",
        required_payload_keys=["target_village_id"],
        notes="Shadow op (alpha): extort a small deterministic resource cut from a target village after delay. Requires mafia_hq.",
    ),

"MAFIA_SABOTAGE": CommandSpec(
    type="MAFIA_SABOTAGE",
    required_payload_keys=["target_village_id"],
    notes="Shadow op (alpha): sabotage a target village after a deterministic delay. Requires mafia_hq.",
),
"MAFIA_INFILTRATE": CommandSpec(
    type="MAFIA_INFILTRATE",
    required_payload_keys=["target_village_id"],
    notes="Shadow op (alpha): infiltrate a target village to obtain deterministic intel after delay. Requires mafia_hq.",
),


    "CRAFT_ITEM": CommandSpec(
        type="CRAFT_ITEM",
        required_payload_keys=["hero_id", "village_id", "blueprint_key", "materials"],
        notes="Craft an equipment item from a blueprint + materials (requires workshop). Payload: {hero_id,village_id,blueprint_key,materials{...}}.",
    ),
    "CRAFT_UNIT_GEAR": CommandSpec(
        type="CRAFT_UNIT_GEAR",
        required_payload_keys=["village_id", "blueprint_id", "quantity"],
        notes="Craft unit gear from blueprint for village units. Payload: {village_id,blueprint_id,quantity,client_tx_id?}.",
    ),
    "CRAFT_UNIT_WEAPON": CommandSpec(
        type="CRAFT_UNIT_WEAPON",
        required_payload_keys=["village_id", "blueprint_id", "quantity"],
        notes="Craft unit weapon from blueprint for village units. Payload: {village_id,blueprint_id,quantity,client_tx_id?}.",
    ),
    "EQUIP_VILLAGERS": CommandSpec(
        type="EQUIP_VILLAGERS",
        required_payload_keys=["village_id", "unitgear_id", "count"],
        notes="Equip villagers with unitgear to create units. Payload: {village_id,unitgear_id,count,client_tx_id?}.",
    ),

"SALVAGE_ITEM": CommandSpec(
    type="SALVAGE_ITEM",
    required_payload_keys=["hero_id", "item_id"],
    notes="Salvage a hero equipment item into deterministic shards. Payload: {hero_id,item_id}.",
),

"CRAFT_HERO_GEAR_FROM_SHARDS": CommandSpec(
    type="CRAFT_HERO_GEAR_FROM_SHARDS",
    required_payload_keys=["hero_id", "rarity"],
    notes="Gear Law: Craft a hero equipment item from rarity shards (deterministic). Payload: {hero_id,rarity}.",
),

"HERO_MARKET_LIST": CommandSpec(
    type="HERO_MARKET_LIST",
    required_payload_keys=["item_id", "price_gold"],
    notes="Hero market MVP: list a HERO_GEAR equipment item for GOLD. Payload: {item_id,price_gold}.",
),

"HERO_MARKET_BUY": CommandSpec(
    type="HERO_MARKET_BUY",
    required_payload_keys=["offer_id"],
    notes="Hero market MVP: buy a listed offer using GOLD (fee to sink). Payload: {offer_id}.",
),

"HERO_MARKET_CANCEL": CommandSpec(
    type="HERO_MARKET_CANCEL",
    required_payload_keys=["offer_id"],
    notes="Hero market MVP: cancel a listed offer (seller only). Payload: {offer_id}.",
),

"PATROL": CommandSpec(
    type="PATROL",
    required_payload_keys=["village_id"],
    notes="Defensive patrol: spend food to reduce personal threat. Payload: {village_id}.",
),


    "GEAR_TRANSFORM": CommandSpec(
        type="GEAR_TRANSFORM",
        required_payload_keys=["hero_id", "village_id", "gear_key", "from_unit", "to_unit", "count"],
        notes="GDD: Transform village troops using crafted gear from hero inventory. Payload: {hero_id,village_id,gear_key,from_unit,to_unit,count}.",
    ),

    "SPELL_CAST": CommandSpec(
        type="SPELL_CAST",
        required_payload_keys=["hero_id", "village_id", "spell_key"],
        notes="GDD: Cast a spell from hero spellbook; deterministic effects (e.g., resource grant). Payload: {hero_id,village_id,spell_key,target?}.",
    ),

    "ALCHEMY_COMBINE": CommandSpec(
        type="ALCHEMY_COMBINE",
        required_payload_keys=[],
        notes=(
            "Alchemy v1: two deterministic variants. "
            "Hero-scoped: {hero_id,recipe_key}. "
            "Village-scoped (v352): {village_id,recipe_id}."
        ),
    ),

    "ENCHANT_ITEM": CommandSpec(
        type="ENCHANT_ITEM",
        required_payload_keys=["hero_id", "item_id"],
        notes="Deterministic enchant: upgrade an equipment item using catalyst salvage. Payload: {hero_id,item_id}.",
    ),

# Map POI dungeons (separate from expeditions)
"DUNGEON_ENTER": CommandSpec(
    type="DUNGEON_ENTER",
    required_payload_keys=["hero_id", "x", "y", "village_id", "squad"],
    notes="Enter a dungeon POI at map (x,y) using a hero and a squad from a village; creates a dungeon run in dungeons.json. Payload: {hero_id,x,y,village_id,squad{militia,archer},tactic?}.",
),

# Backward-compat aliases (do not remove yet)
    "DUNGEON_START": CommandSpec(
        type="DUNGEON_START",
        required_payload_keys=[],
        notes="Alias for EXPEDITION_START (legacy dungeon).",
    ),
"DUNGEON_CHOOSE": CommandSpec(
    type="DUNGEON_CHOOSE",
    required_payload_keys=["dungeon_id", "choice_id"],
    notes="Legacy dungeon text-based choice (kept for expeditions).",
),
    "EQUIP_GEAR": CommandSpec(
        type="EQUIP_GEAR",
        required_payload_keys=["item_id", "slot"],
        notes="KROK 102.3: Equip an equipment item from stash to a slot (head/body/weapon).",
    ),
    "UNEQUIP_GEAR": CommandSpec(
        type="UNEQUIP_GEAR",
        required_payload_keys=["slot"],
        notes="KROK 102.3: Unequip an item from a slot (head/body/weapon).",
    ),
    "DUNGEON_RAID": CommandSpec(
        type="DUNGEON_RAID",
        required_payload_keys=["x", "y", "troops", "choice"],
        notes="KROK 69: New dungeon raid command - 3 rooms, combat encounters, choice modifiers.",
    ),

    "SCAN_AREA": CommandSpec(
        type="SCAN_AREA",
        required_payload_keys=["x","y","radius"],
        notes="Fog-of-war scan: reveal tiles around (x,y) for the player. Costs small resources; deterministic.",
    ),

    "RESEARCH_BOOK_APPLY": CommandSpec(
        type="RESEARCH_BOOK_APPLY",
        required_payload_keys=["book_id"],
        notes="Apply a research book to choose a mutually exclusive branch (anti-uniform builds). Consumes the book item. Payload: {book_id}.",
    ),


}

# Freeze command registry to prevent runtime mutation in locked scope.
COMMAND_SET = MappingProxyType({
    k: CommandSpec(
        type=v.type,
        required_payload_keys=tuple(v.required_payload_keys),
        notes=v.notes,
        allowed_once_per_player=v.allowed_once_per_player,
    )
    for k, v in _COMMAND_SET_MUT.items()
})

def is_allowed_command(command_type: str) -> bool:
    return command_type in COMMAND_SET

def validate_payload(command_type: str, payload: Dict[str, Any]) -> Optional[str]:
    spec = COMMAND_SET.get(command_type)
    if spec is None:
        return "unknown_command"
    if not isinstance(payload, dict):
        return "invalid_payload_type"

    # Compatibility rules:
    # TRAIN may use legacy 'amount' instead of 'count'
    # ATTACK may use legacy 'militia' instead of 'troops'
    # BUILD must include village_id+building; FOUND_VILLAGE payload may be empty.

    if command_type in ("FOUND_VILLAGE", "EXPEDITION"):
        return None

    if command_type == "REGISTER":
        for k in ["nickname", "village_name", "x", "y"]:
            if k not in payload:
                return f"missing_{k}"
        try:
            int(payload.get("x"))
            int(payload.get("y"))
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            return "bad_coords"
        if not str(payload.get("nickname") or "").strip():
            return "missing_nickname"
        if not str(payload.get("village_name") or "").strip():
            return "missing_village_name"
        return None
    if command_type == "TRAVEL_START":
        if "to_x" not in payload or "to_y" not in payload:
            return "travel_bad_payload"
        try:
            int(payload.get("to_x"))
            int(payload.get("to_y"))
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            return "travel_bad_coords"
        mode = payload.get("mode")
        if mode is not None and str(mode).strip().lower() not in ("walk",):
            return "travel_bad_payload"
        return None

    if command_type == "EXPEDITION_START":
        # Dual surface:
        #  - ALPHA: {expedition_id}
        #  - D&D (content-loop): {x,y}
        if "expedition_id" in payload:
            if not str(payload.get("expedition_id") or "").strip():
                return "expedition_bad_payload"
            return None
        if "x" not in payload or "y" not in payload:
            return "expedition_bad_payload"
        try:
            int(payload.get("x"))
            int(payload.get("y"))
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            return "expedition_bad_payload"
        return None

    if command_type == "EXPEDITION_CHOOSE":
        # Dual surface:
        #  - ALPHA: {expedition_id, choice_id}
        #  - D&D (content-loop): {session_id, choice}
        if "expedition_id" in payload or "choice_id" in payload:
            if not str(payload.get("expedition_id") or "").strip():
                return "expedition_bad_payload"
            if not str(payload.get("choice_id") or "").strip():
                return "expedition_bad_payload"
            return None
        if "session_id" not in payload or "choice" not in payload:
            return "expedition_bad_payload"
        if not str(payload.get("session_id") or "").strip():
            return "expedition_bad_payload"
        c = payload.get("choice")
        if not isinstance(c, str) or not c.strip():
            return "expedition_bad_payload"
        return None


    if command_type == "HERO_BUY_PERK":
        if not str(payload.get("perk_key") or "").strip():
            return "missing_perk_key"
        return None


    if command_type == "HERO_PERK_SPEND":
        # Accept two payload shapes:
        #  - legacy: {perk_key}
        #  - rank spend: {perk_id, points}
        if str(payload.get("perk_key") or "").strip():
            return None
        if not str(payload.get("perk_id") or "").strip():
            return "missing_perk_id"
        if "points" not in payload:
            return "missing_points"
        try:
            pts = int(payload.get("points") or 0)
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            return "perk_points_invalid"
        if pts <= 0:
            return "perk_points_invalid"
        return None

    if command_type == "HERO_CAST_SPELL":
        if not str(payload.get("hero_id") or "").strip():
            return "missing_hero_id"
        if not str(payload.get("spell_key") or "").strip():
            return "missing_spell_key"
        # target_village_id is optional depending on spell
        return None

    if command_type == "SPELL_SCROLL_USE":
        if not str(payload.get("scroll_key") or "").strip():
            return "missing_scroll_key"
        return None

    if command_type == "TECH_NOTE_USE":
        if not str(payload.get("tech_id") or "").strip():
            return "missing_tech_id"
        return None

    if command_type == "WAR_DECLARE":
        if not str(payload.get("defender_id") or "").strip():
            return "missing_defender_id"
        if not str(payload.get("goal") or "").strip():
            return "missing_goal"
        return None

    if command_type in ("WAR_ACCEPT", "WAR_SURRENDER"):
        if not str(payload.get("war_id") or "").strip():
            return "missing_war_id"
        return None

    if command_type == "SIEGE_START":
        if not str(payload.get("defender_village_id") or "").strip():
            return "missing_defender_village_id"
        return None

    if command_type == "SIEGE_REINFORCE":
        if not str(payload.get("siege_id") or "").strip():
            return "missing_siege_id"
        if "add_ticks" not in payload:
            return "missing_add_ticks"
        try:
            int(payload.get("add_ticks"))
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            return "bad_add_ticks"
        return None

    if command_type in ("SIEGE_BREACH", "SIEGE_CANCEL"):
        if not str(payload.get("siege_id") or "").strip():
            return "missing_siege_id"
        return None

    if command_type == "HERO_EQUIP_ITEM":
        if not str(payload.get("hero_id") or "").strip():
            return "missing_hero_id"
        if not str(payload.get("item_id") or "").strip():
            return "missing_item_id"
        slot = str(payload.get("slot") or "").strip().lower()
        if slot not in ("head", "body", "weapon", "trinket"):
            return "bad_slot"
        return None

    if command_type == "HERO_UNEQUIP_SLOT":
        if not str(payload.get("hero_id") or "").strip():
            return "missing_hero_id"
        slot = str(payload.get("slot") or "").strip().lower()
        if slot not in ("head", "body", "weapon", "trinket"):
            return "bad_slot"
        return None

    if command_type == "EXPEDITION_SEND":
        # ALPHA v1: {hero_id, expedition_key} (optional client_request_id).
        # Legacy compatibility: {mission_id} (if present, accept).
        if ("mission_id" in payload):
            return None
        if ("hero_id" not in payload) or ("expedition_key" not in payload):
            return "missing_hero_id_or_expedition_key"
        return None

    if command_type == "EXPEDITION_START":
        # ALPHA v1: {expedition_id}. Legacy: {job_id}.
        if ("expedition_id" in payload) or ("job_id" in payload):
            return None
        return "missing_expedition_id"

    if command_type == "EXPEDITION_CHOOSE":
        # ALPHA v1: {expedition_id, choice_id}. Legacy: {run_id, choice}.
        if ("expedition_id" in payload) and (("choice_id" in payload) or ("choice" in payload)):
            return None
        if ("run_id" in payload) and ("choice" in payload):
            return None
        return "missing_expedition_id_or_choice"

    if command_type == "DUNGEON_CHOOSE":
        # New dungeon: {dungeon_id, choice}. Legacy alias: {run_id, choice}.
        if ("dungeon_id" in payload) and ("choice" in payload):
            return None
        if ("run_id" in payload) and ("choice" in payload):
            return None
        return "missing_dungeon_id_or_choice"
    
    if command_type == "EQUIP_GEAR":
        if not isinstance(payload, dict):
            return "payload must be object"
        slot = str(payload.get("slot") or "").lower()
        if slot not in ("head", "body", "weapon"):
            return "slot must be 'head', 'body', or 'weapon'"
        if not payload.get("item_id"):
            return "item_id required"
        return None
    
    if command_type == "UNEQUIP_GEAR":
        if not isinstance(payload, dict):
            return "payload must be object"
        slot = str(payload.get("slot") or "").lower()
        if slot not in ("head", "body", "weapon"):
            return "slot must be 'head', 'body', or 'weapon'"
        return None
    
    if command_type == "DUNGEON_RAID":
        if not isinstance(payload, dict):
            return "payload must be object"
        if not isinstance(payload.get("x"), int) or not isinstance(payload.get("y"), int):
            return "x and y (integers) required"
        if not isinstance(payload.get("troops"), dict):
            return "troops (dict) required"
        # KROK 100: Accept canonical choices (breach/hold/gamble) and legacy (cautious/balanced/brutal)
        # Legacy values will be mapped in dungeon_raid.py
        raw_choice = str(payload.get("choice") or "").lower()
        canonical_choices = ("breach", "hold", "gamble")
        legacy_choices = ("cautious", "balanced", "brutal")
        if raw_choice not in canonical_choices and raw_choice not in legacy_choices:
            return "choice must be 'breach', 'hold', 'gamble' (or legacy: 'cautious', 'balanced', 'brutal')"
        return None

    if command_type == "SCOUT_SEND":
        for k in ["to_x", "to_y"]:
            if k not in payload:
                return f"missing_{k}"
        try:
            int(payload.get("to_x"))
            int(payload.get("to_y"))
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            return "bad_coords"
        return None

    if command_type == "RESEARCH_START":
        # v351: allow village-scoped research start (village_id + research_key)
        if isinstance(payload.get("village_id"), str) and str(payload.get("village_id") or "").strip():
            if not isinstance(payload.get("research_key"), str) or not str(payload.get("research_key") or "").strip():
                return "missing_research_key"
            return None

        # legacy: player tech research
        if "tech_id" not in payload:
            return "missing_tech_id"
        if not str(payload.get("tech_id") or "").strip():
            return "missing_tech_id"
        return None

    if command_type == "VILLAGE_UPGRADE_START":
        if "village_id" not in payload:
            return "missing_village_id"
        if "building_id" not in payload and "building" not in payload:
            return "missing_building_id"
        if "building_id" in payload and not str(payload.get("building_id") or "").strip():
            return "missing_building_id"
        if "building_id" not in payload and not str(payload.get("building") or "").strip():
            return "missing_building_id"
        return None

    if command_type == "RESEARCH_CLAIM":
        if "tech_id" not in payload:
            return "missing_tech_id"
        if not str(payload.get("tech_id") or "").strip():
            return "missing_tech_id"
        return None

    if command_type == "MAFIA_EXTORT":
        if "target_village_id" not in payload:
            return "missing_target_village_id"
        if not str(payload.get("target_village_id") or "").strip():
            return "missing_target_village_id"
        return None

    if command_type == "HERO_REST":
        if "ticks" not in payload:
            return "missing_ticks"
        try:
            t = int(payload.get("ticks"))
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            return "bad_ticks"
        if t <= 0:
            return "bad_ticks"
        return None

    if command_type == "DUNGEON_START":
        # legacy start: no required payload (run_id is derived from client_request_id)
        return None

    if command_type == "TRAIN":
        for k in ["village_id", "unit"]:
            if k not in payload:
                return f"missing_{k}"
        if ("count" not in payload) and ("amount" not in payload):
            return "missing_count"
        return None

    if command_type in ("ATTACK", "BATTLE_START"):
        for k in ["from_village_id", "to_village_id"]:
            if k not in payload:
                return f"missing_{k}"
        if ("troops" not in payload) and ("militia" not in payload):
            return "missing_troops"
        return None



    if command_type in ("CLAIM_TILE", "CAPTURE_TILE"):
        for k in ["x","y"]:
            if k not in payload:
                return f"missing_{k}"
        try:
            int(payload.get("x"))
            int(payload.get("y"))
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
            return "bad_coords"
        return None

    if command_type == "CLAIM_REWARD":
        if "quest_id" not in payload:
            return "missing_quest_id"
        return None

    if command_type == "DAO_PROPOSE":
        # accept either {proposal:{...}} or inline {type,payload}
        if "proposal" in payload:
            if not isinstance(payload.get("proposal"), dict):
                return "invalid_proposal"
            # minimal: must have 'type' inside proposal
            if not payload["proposal"].get("type"):
                return "missing_type"
            return None
        if "type" not in payload:
            return "missing_type"
        return None

    if command_type == "DAO_VOTE":
        if "proposal_id" not in payload:
            return "missing_proposal_id"
        if "vote" not in payload:
            return "missing_vote"
        return None

    if command_type == "EXPEDITION":
        # no payload required
        return None

    if command_type == "DUNGEON_ENTER":
        # MVP map surface: x/y is enough at command-write time. The tick runner
        # deterministically derives hero_id, village_id, and squad from SSOT
        # state, then verifies the POI server-side before applying.
        if ("x" in payload) and ("y" in payload):
            return None
        # Back-compat (tests): allow minimal enter by dungeon_id when map coords/squad are resolved by engine.
        if ("dungeon_id" in payload) and ("hero_id" in payload):
            return None

    # default strict required keys
    for k in spec.required_payload_keys:
        if k not in payload:
            return f"missing_{k}"
    return None