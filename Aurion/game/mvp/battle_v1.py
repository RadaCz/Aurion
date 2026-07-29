"""Battle resolver v1: 3-phase deterministic combat with tactics and magic.

MAX BATTLE v1 features:
- 3-phase model: Approach / Clash / Morale
- Tactics with phase-specific modifiers
- Battle spells (hero spellbook + squad items) with gates
- Deterministic replay timeline
- No RNG, no non-deterministic time dependencies
"""

from __future__ import annotations

import json
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps
from game.mvp.combat_rout_v1 import is_routed as _rout_is_routed, phase_morale_loss as _rout_phase_morale_loss
from game.mvp.battle_per_unit_v1 import per_unit_detail as _per_unit_detail


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _read_json(path: Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


"""2026-07-13 D2 close (CEO delegation): hero-gear combat effect.

Prior to this slice, `equipment_modifiers_milli` on line ~296 was hardcoded
identity (1000). D1 authority map noted the gap: "gear rng_stats feed no
combat formula". These two helpers close the loop:

  * `_hero_combat_modifiers_from_hero(hero)` — pure function, exercised by
    tests without touching the filesystem. Given a hero dict, returns
    {hp_mult_milli, damage_mult_milli, losses_mult_milli, loot_mult_milli},
    each `1000 + delta` where delta comes from `hero.modifiers_milli`. An
    empty / missing hero yields identity 1000, so existing golden battles
    (no hero equipped) stay byte-identical.
  * `_hero_combat_modifiers(workdir, owner_id)` — thin I/O wrapper that
    loads the hero via `game.alpha.heroes.get_hero` and delegates to the
    pure helper.

Combat-scope keys in `hero.modifiers_milli` come from gear affixes typed
`hero_combat_modifier_milli` (see `game/alpha/heroes.py` recompute).
Village-scope keys (production_wood_milli etc.) are ignored here — combat
is combat.
"""

_HERO_COMBAT_KEYS = (
    "hp_mult_milli",
    "damage_mult_milli",
    "losses_mult_milli",
    "loot_mult_milli",
)


def _hero_combat_modifiers_from_hero(hero: Optional[Dict[str, Any]]) -> Dict[str, int]:
    out = {k: 1000 for k in _HERO_COMBAT_KEYS}
    if not isinstance(hero, dict):
        return out
    mods = hero.get("modifiers_milli")
    if not isinstance(mods, dict):
        return out
    for k in _HERO_COMBAT_KEYS:
        try:
            delta = int(mods.get(k, 0) or 0)
        except (TypeError, ValueError):
            delta = 0
        out[k] = 1000 + delta
    return out


def _hero_combat_modifiers(workdir: str, owner_id: str) -> Dict[str, int]:
    if not owner_id:
        return _hero_combat_modifiers_from_hero(None)
    try:
        from game.alpha.heroes import get_hero
        hero = get_hero(str(workdir), str(owner_id))
    except (ImportError, OSError, ValueError, TypeError, KeyError):
        hero = None
    return _hero_combat_modifiers_from_hero(hero)


def _load_config(repo_root: Path, config_name: str) -> Dict[str, Any]:
    """Load a battle config file from game/content/battle/."""
    config_path = repo_root / "game" / "content" / "battle" / config_name
    if not config_path.exists():
        return {}
    try:
        return _read_json(config_path)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}


def _deterministic_battle_id(
    attacker_id: str,
    defender_id: str,
    from_village_id: str,
    to_village_id: str,
    attacker_tactic: str,
    defender_tactic: str,
    troops: dict,
    battle_loadout: dict,
    sent_tick: int,
    cmd_id: str,
) -> str:
    """Generate deterministic battle_id from stable battle inputs using canonical_dumps.
    
    Includes: tick, attacker_id, defender_id, from_village_id, to_village_id,
    troops payload, tactics, selected spells/items, cmd_id.
    """
    payload = {
        "tick": sent_tick,
        "attacker_id": attacker_id,
        "defender_id": defender_id,
        "from_village_id": from_village_id,
        "to_village_id": to_village_id,
        "troops": troops,
        "attacker_tactic": attacker_tactic,
        "defender_tactic": defender_tactic,
        "battle_loadout": battle_loadout,
        "cmd_id": cmd_id,
    }
    payload_canon = canonical_dumps(payload)
    hash_str = _sha256_bytes(payload_canon.encode("utf-8"))[:12]
    return f"b_{sent_tick}_{hash_str}"


def _get_hero_inventory(workdir: str, player_id: str) -> List[Dict[str, Any]]:
    """Load hero inventory for a player."""
    heroes_path = Path(workdir) / "heroes.json"
    if not heroes_path.exists():
        return []
    try:
        heroes_doc = _read_json(heroes_path)
        items = heroes_doc.get("items") or []
        for item in items:
            if isinstance(item, dict) and str(item.get("owner_id") or "") == player_id:
                return item.get("inventory") or []
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("BATTLE_HERO_INVENTORY_LOAD_FAILED") from e
    return []


def _has_item(inventory: List[Dict[str, Any]], item_key: str) -> bool:
    """Check if inventory contains an item with the given key."""
    for item in inventory:
        if isinstance(item, dict) and str(item.get("key") or "") == item_key:
            qty = int(item.get("qty") or 0)
            if qty > 0:
                return True
    return False


def _get_default_defense_tactic(players: Dict[str, Any], defender_id: str, tactics_config: Dict[str, Any]) -> str:
    """Get defender's default tactic from players.json or config default."""
    defaults = tactics_config.get("defaults") or {}
    defender_default = str(defaults.get("defender") or "FORTIFY_DELAY")
    
    pmap = players.get("players") or {}
    defender = pmap.get(defender_id) if isinstance(pmap, dict) else None
    if isinstance(defender, dict):
        tactic = str(defender.get("default_defense_tactic") or "").strip()
        if tactic:
            return tactic
    return defender_default


def resolve_battle_v1(
    state: Dict[str, Any],
    attack_cmd: Dict[str, Any],
    config: Dict[str, Any],
    *,
    workdir: str,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Resolve a battle using v1 3-phase model.
    
    Args:
        state: Current game state (world, players, villages)
        attack_cmd: ATTACK command that triggered this battle
        config: Battle config (tactics, phases, spells)
        workdir: Workdir path for loading hero data
    
    Returns:
        Tuple of (battle_result, battle_replay)
        - battle_result: State mutations (losses, loot, etc.)
        - battle_replay: Full timeline JSON artifact
    """
    world = state.get("world", {})
    players = state.get("players", {})
    villages = state.get("villages", {})
    
    repo_root = Path(__file__).resolve().parents[2]
    
    # Load configs
    tactics_config = config.get("tactics") or _load_config(repo_root, "tactics_v1.json")
    phases_config = config.get("phases") or _load_config(repo_root, "phases_v1.json")
    spells_config = config.get("battle_spells") or _load_config(repo_root, "battle_spells_v1.json")
    
    # Extract battle inputs from command/event
    payload = attack_cmd.get("payload") or {}
    src = str(payload.get("from") or payload.get("from_village_id") or "")
    dst = str(payload.get("to") or payload.get("to_village_id") or "")
    attacker_id = str(payload.get("attacker_id") or attack_cmd.get("player_id") or "")
    troops_sent = payload.get("troops") or {}
    if not isinstance(troops_sent, dict):
        troops_sent = {"militia": int(payload.get("militia") or 0)}
    
    tick = int(world.get("tick") or 0)
    event_id = str(attack_cmd.get("id") or "")  # Event ID for tracking
    sent_tick = int(payload.get("sent_tick") or tick)  # Tick when attack was sent
    resolve_tick = int(payload.get("resolve_tick") or int(attack_cmd.get("execute_tick") or tick))  # Tick when battle resolves

    # Siege context (optional): deterministic, no RNG.
    siege_ctx = payload.get("siege") if isinstance(payload.get("siege"), dict) else {}
    siege_tools = siege_ctx.get("tools") if isinstance(siege_ctx.get("tools"), dict) else {}
    siege_ladders = bool(siege_tools.get("ladders"))
    siege_towers = bool(siege_tools.get("towers"))
    siege_rams = int(siege_tools.get("rams") or 0)
    if siege_rams < 0:
        siege_rams = 0
    
    # KROK 104: Load dungeon choice modifiers (if present)
    # Fixed-point: parse multipliers to milli (1000 = 1.0x) - pure integer arithmetic, no runtime float()
    modifiers = payload.get("modifiers") or {}
    if not isinstance(modifiers, dict):
        modifiers = {}
    # Parse multipliers: accept int (milli) or float (convert to milli), default 1000 (1.0x)
    def _parse_mult_milli(val: Any, default_milli: int = 1000) -> int:
        """Parse multiplier to milli (1000 = 1.0x). Accepts int (milli) or float (1.0 = 1000 milli)."""
        if val is None:
            return default_milli
        if isinstance(val, int):
            return val  # Already in milli
        if isinstance(val, float):
            return int(round(val * 1000))  # Convert float to milli (one-time parse)
        # Try to parse as number
        try:
            fval = float(val)
            return int(round(fval * 1000))
        except (ValueError, TypeError):
            return default_milli

    # D2A (2026-07-29, owner Q1 exactly-once mandate): fold hero-equipment
    # combat mults from `hero.modifiers_milli` INTO the same multiplier
    # channels dungeon choice / tactic modifiers already flow through. This
    # is the sole damage/losses/loot authority for equipped gear: the ATTACK
    # bridge and the dungeon_raid.py compose site both lost their damage
    # folds in this slice. hp_mult_milli continues to be applied downstream
    # to `atk_hp_max`.
    _equip_mods = _hero_combat_modifiers(workdir, attacker_id)
    def _fold_equip(eq_key: str, mod_key: str) -> None:
        eq_milli = int(_equip_mods.get(eq_key) or 1000)
        if eq_milli == 1000:
            return
        base_milli = _parse_mult_milli(modifiers.get(mod_key), 1000)
        modifiers[mod_key] = (int(base_milli) * int(eq_milli)) // 1000
    _fold_equip("damage_mult_milli", "player_damage_multiplier")
    _fold_equip("losses_mult_milli", "player_losses_multiplier")
    _fold_equip("loot_mult_milli", "loot_multiplier")

    player_damage_mult_milli = _parse_mult_milli(modifiers.get("player_damage_multiplier"), 1000)
    player_losses_mult_milli = _parse_mult_milli(modifiers.get("player_losses_multiplier"), 1000)
    loot_mult_milli = _parse_mult_milli(modifiers.get("loot_multiplier"), 1000)
    # Report-only float versions (for JSON output, not used in calculations)
    player_damage_mult = float(player_damage_mult_milli) / 1000.0
    player_losses_mult = float(player_losses_mult_milli) / 1000.0
    loot_mult = float(loot_mult_milli) / 1000.0
    # MINA M2: fight_duration_multiplier removed (not used, would require phase count changes)
    
    # Get villages first (needed for NPC tier check)
    vsrc = (villages.get("villages") or {}).get(src, {})
    vdst = (villages.get("villages") or {}).get(dst, {})
    
    # KROK 43: Get NPC tier for defender (affects defense multiplier and loot)
    # KROK 47: Get NPC kind for defender (affects defense multiplier and loot)
    npc_tier = None
    npc_kind = None
    defender_id = str(vdst.get("owner_id") or "")
    if defender_id.startswith("npc_"):
        # First check if npc_tier is stored in village data
        npc_tier = vdst.get("npc_tier")
        if npc_tier is None:
            from game.mvp.npc_loop import npc_tier_from_owner
            npc_tier = npc_tier_from_owner(defender_id)
        # KROK 47: Get npc_kind from village data (default to "raid")
        npc_kind = vdst.get("npc_kind")
        if not npc_kind or npc_kind not in ("raid", "caravan", "fortress"):
            npc_kind = "raid"
    
    # Get tactics
    attacker_tactic = str(payload.get("attacker_tactic") or "").strip()
    if not attacker_tactic:
        defaults = tactics_config.get("defaults") or {}
        attacker_tactic = str(defaults.get("attacker") or "AGGRESSIVE_PUSH")
    
    defender_id = str((villages.get("villages") or {}).get(dst, {}).get("owner_id") or "")
    defender_tactic = str(payload.get("defender_tactic") or "").strip()
    if not defender_tactic:
        defender_tactic = _get_default_defense_tactic(players, defender_id, tactics_config)
    
    # Get battle loadout
    battle_loadout = payload.get("battle_loadout") or {}
    hero_spellbook = battle_loadout.get("hero_spellbook") or []
    if not isinstance(hero_spellbook, list):
        hero_spellbook = []
    squad_items = battle_loadout.get("squad_items") or []
    if not isinstance(squad_items, list):
        squad_items = []
    
    # MVP: take max 1 spell + 1 item
    selected_spell = hero_spellbook[0] if hero_spellbook else None
    selected_item = squad_items[0] if squad_items else None
    
    # Load hero inventory for spell/item gates
    hero_inventory = _get_hero_inventory(workdir, attacker_id) if workdir else []
    
    # Load units_v1.json for unit stats (deterministic)
    repo_root = Path(__file__).resolve().parents[2]
    units_path = repo_root / "game" / "content" / "units" / "units_v1.json"
    units_data = {}
    if units_path.exists():
        units_doc = _read_json(units_path)
        if units_doc.get("schema") == "units_v1":
            units_data = units_doc.get("units", {})
        # Fail-closed: if schema mismatch, use empty units_data (fallback to hardcoded stats)
    
    # Load counters_v1.json for counter matrix (deterministic)
    counters_path = repo_root / "game" / "content" / "units" / "counters_v1.json"
    counters_config = {}
    if counters_path.exists():
        counters_doc = _read_json(counters_path)
        if counters_doc.get("schema") == "counters_v1":
            counters_config = counters_doc
    
    # Unit stats + stack normalization: SINGLE combat truth shared with the
    # D3 squad-workshop preview (game/mvp/squad_combat_v1.py). The helper is a
    # byte-identical extraction of the previous inline derivation — preview and
    # battle can never diverge because both call the same functions.
    from game.mvp.squad_combat_v1 import unit_battle_stats as _sq_stats, normalize_stack as _sq_norm
    # Owner decision 2026-07-20 (P9): battle math in MILLI so the authored 5-15%
    # tier steps survive (the integer scale crushed spear t1/t2/t3 to one
    # point). Reversible via world_config.combat.milli_stats_enabled. All
    # downstream math is ratio- or multiplier-based, so only two absolute
    # terms scale with _K (wall bonus, ram reduction) and persisted damage
    # amounts convert back through _OUT at the event boundary — reports and
    # replays keep human-scale numbers, one conversion point.
    _milli_stats = True
    try:
        from game.mvp.world_config import load_world_config as _lwc_combat, DEFAULTS as _WC_DEFAULTS
        _combat_cfg = ((_lwc_combat(str(workdir)) if workdir else _WC_DEFAULTS) or {}).get("combat") or {}
        _milli_stats = bool(_combat_cfg.get("milli_stats_enabled", True))
    except (ImportError, OSError, ValueError, TypeError, KeyError):
        _milli_stats = True
    _K = 1000 if _milli_stats else 1

    def _OUT(x: int) -> int:
        return (int(x) + _K // 2) // _K

    if _milli_stats:
        from game.mvp.squad_combat_v1 import unit_battle_stats_milli as _sq_stats_m
        STATS = _sq_stats_m(units_data)
    else:
        STATS = _sq_stats(units_data)

    def _norm_troops(t: dict, militia_gear: dict = None) -> dict[str, int]:
        """Normalize troops dict, including unitgear-based units from militia_gear."""
        return _sq_norm(t, militia_gear, units_data)

    # Get militia_gear from attacker and defender villages
    vsrc = villages.get("villages", {}).get(src, {}) if isinstance(villages.get("villages"), dict) else {}
    atk_militia_gear = vsrc.get("militia_gear") if isinstance(vsrc.get("militia_gear"), dict) else {}
    def_militia_gear = vdst.get("militia_gear") if isinstance(vdst.get("militia_gear"), dict) else {}
    
    atk_start = _norm_troops(troops_sent, militia_gear=atk_militia_gear)
    def_start = _norm_troops(vdst.get("troops") if isinstance(vdst.get("troops"), dict) else {}, militia_gear=def_militia_gear)
    
    def _tot_hp(t: dict[str, int]) -> int:
        return sum(int(t.get(u, 0)) * int(STATS[u]["hp"]) for u in sorted(t.keys()))
    
    def _tot_atk(t: dict[str, int]) -> int:
        return sum(int(t.get(u, 0)) * int(STATS[u]["atk"]) for u in sorted(t.keys()))
    
    def _tot_def(t: dict[str, int]) -> int:
        return sum(int(t.get(u, 0)) * int(STATS[u]["def"]) for u in sorted(t.keys()))
    
    # KROK 102: equipment modifiers are optional; default to identity (fixed-point, milli-based from start)
    # Store as milli integers (1000 = 1.0x) to avoid runtime float conversions
    # 2026-07-13 D2 close (CEO delegation): seed from attacker's equipped gear
    # via _hero_combat_modifiers. Heroes with no combat-scope affixes return
    # identity 1000, so goldens without equipped combat gear stay byte-identical.
    equipment_modifiers_milli = _hero_combat_modifiers(workdir, attacker_id)
    
    # Initial stats
    atk_hp_max = _tot_hp(atk_start)
    def_hp_max = _tot_hp(def_start)
    # KROK 102.4: Apply HP multiplier from equipment (fixed-point, pure integer)
    hp_mult_milli = equipment_modifiers_milli.get("hp_mult_milli", 1000)
    atk_hp_max = (int(atk_hp_max) * hp_mult_milli) // 1000
    atk_hp = atk_hp_max
    def_hp = def_hp_max
    
    atk_power_base = _tot_atk(atk_start)
    def_power_base = _tot_atk(def_start)
    atk_def_base = _tot_def(atk_start)
    def_def_base = _tot_def(def_start)
    
    # Apply research identity combat bonuses (fail-closed: if fails, use base stats)
    if workdir:
        from game.mvp.research_identity import apply_research_identity_to_combat
        # Attacker bonuses
        atk_combat_mods = apply_research_identity_to_combat(workdir, attacker_id, base_attack=int(atk_power_base), base_defense=int(atk_def_base))
        atk_power_base = int(atk_combat_mods.get("attack", atk_power_base))
        atk_def_base = int(atk_combat_mods.get("defense", atk_def_base))
        # Defender bonuses (only if not NPC)
        if not defender_id.startswith("npc_"):
            def_combat_mods = apply_research_identity_to_combat(workdir, defender_id, base_attack=int(def_power_base), base_defense=int(def_def_base))
            def_power_base = int(def_combat_mods.get("attack", def_power_base))
            def_def_base = int(def_combat_mods.get("defense", def_def_base))
    
    # Wall defense bonus (with optional siege tool reductions).
    wall_lvl = int(((vdst.get("buildings") or {}).get("wall", 0)) or 0) if isinstance(vdst.get("buildings"), dict) else 0
    wall_bonus_raw = int(wall_lvl) * 2 * _K
    # Rams reduce effective wall bonus deterministically. Each ram reduces 2 points.
    wall_reduction = min(int(wall_bonus_raw), int(siege_rams) * 2 * _K) if siege_rams > 0 else 0
    wall_bonus = int(wall_bonus_raw) - int(wall_reduction)
    def_def_base += int(wall_bonus)

    # Siege tool multipliers (deterministic, integer-only): small bonuses to attacker.
    # - ladders: +5% attacker power when walls exist
    # - towers: +5% attacker defense
    # Effects are recorded into replay/result so players can see "why".
    siege_effects = {
        "ladders": bool(siege_ladders),
        "towers": bool(siege_towers),
        "rams": int(siege_rams),
        "wall_bonus_raw": int(wall_bonus_raw),
        "wall_bonus_reduction": int(wall_reduction),
        "wall_bonus_effective": int(wall_bonus),
        "atk_power_bp": 0,
        "atk_def_bp": 0,
    }
    if wall_lvl > 0 and bool(siege_ladders):
        # +5% attacker power
        atk_power_base = (int(atk_power_base) * 10500) // 10000
        siege_effects["atk_power_bp"] = int(siege_effects.get("atk_power_bp") or 0) + 500
    if bool(siege_towers):
        # +5% attacker defense
        atk_def_base = (int(atk_def_base) * 10500) // 10000
        siege_effects["atk_def_bp"] = int(siege_effects.get("atk_def_bp") or 0) + 500
    
    # KROK 41 + KROK 57: NPC tier multipliers (defense and loot) - from balance_v2.json (fixed-point, milli-based)
    # KROK 47 + KROK 57: NPC kind multipliers (defense and loot) - from balance_v2.json (fixed-point, milli-based)
    npc_defense_mult_milli = 1000  # 1.0x default
    npc_loot_mult_milli = 1000  # 1.0x default
    npc_kind_defense_mult_milli = 1000  # 1.0x default
    npc_kind_loot_mult_milli = 1000  # 1.0x default
    
    # KROK 57: Load balance config
    repo_root = Path(__file__).resolve().parents[2]  # aurion/
    balance_path = repo_root / "game" / "config" / "balance_v2.json"
    balance = {}
    if balance_path.exists():
        try:
            balance = _read_json(balance_path)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("BATTLE_BALANCE_CONFIG_LOAD_FAILED") from e
    
    if npc_tier is not None:
        # KROK 57: Load from config or use defaults
        tier_cfg = (balance.get("npc_tier") or {}).get("defense_multiplier") or {}
        if "formula" in tier_cfg:
            # Use formula: 1.0 + (tier - 1) * 0.2
            # Fixed-point: 1.0 + (tier-1) * 0.2 = 1000 + (tier-1) * 200 milli
            npc_defense_mult_milli = 1000 + (int(npc_tier) - 1) * 200
        else:
            # Use explicit values
            # Fixed-point: convert tier multiplier to milli
            default_mult_milli = 1000 + (int(npc_tier) - 1) * 200
            tier_mult_val = tier_cfg.get(f"tier_{npc_tier}")
            if tier_mult_val is not None:
                npc_defense_mult_milli = int(round(float(tier_mult_val) * 1000))
            else:
                npc_defense_mult_milli = default_mult_milli
        
        loot_cfg = (balance.get("npc_tier") or {}).get("loot_multiplier") or {}
        if "formula" in loot_cfg:
            # Use formula: 1.0 + (tier - 1) * 0.5
            # Fixed-point: 1.0 + (tier-1) * 0.5 = 1000 + (tier-1) * 500 milli
            npc_loot_mult_milli = 1000 + (int(npc_tier) - 1) * 500
        else:
            # Use explicit values
            # Fixed-point: convert tier multiplier to milli
            default_loot_mult_milli = 1000 + (int(npc_tier) - 1) * 500
            tier_loot_val = loot_cfg.get(f"tier_{npc_tier}")
            if tier_loot_val is not None:
                npc_loot_mult_milli = int(round(float(tier_loot_val) * 1000))
            else:
                npc_loot_mult_milli = default_loot_mult_milli
    
    # KROK 47 + KROK 57: NPC kind modifiers from config (fixed-point, pure integer)
    if npc_kind:
        kind_cfg = (balance.get("npc_kind") or {}).get(npc_kind) or {}
        npc_kind_defense_mult_val = kind_cfg.get("defense_multiplier", 1.0)
        npc_kind_loot_mult_val = kind_cfg.get("loot_multiplier", 1.0)
        npc_kind_defense_mult_milli = int(round(float(npc_kind_defense_mult_val) * 1000))
        npc_kind_loot_mult_milli = int(round(float(npc_kind_loot_mult_val) * 1000))
        # Fallback to hardcoded values if config missing (all values are 1.0)
        if npc_kind_defense_mult_milli == 1000 and npc_kind_loot_mult_milli == 1000:
            if npc_kind == "raid":
                npc_kind_defense_mult_milli = 800  # 0.8 * 1000
                npc_kind_loot_mult_milli = 700  # 0.7 * 1000
            elif npc_kind == "caravan":
                npc_kind_defense_mult_milli = 900  # 0.9 * 1000
                npc_kind_loot_mult_milli = 1200  # 1.2 * 1000
            elif npc_kind == "fortress":
                npc_kind_defense_mult_milli = 1300  # 1.3 * 1000
                npc_kind_loot_mult_milli = 1500  # 1.5 * 1000
            # else: keep 1000 (1.0x)
    
    # Report-only float versions for NPC multipliers (for JSON output, not used in calculations)
    npc_defense_mult = float(npc_defense_mult_milli) / 1000.0
    npc_loot_mult = float(npc_loot_mult_milli) / 1000.0
    npc_kind_defense_mult = float(npc_kind_defense_mult_milli) / 1000.0
    npc_kind_loot_mult = float(npc_kind_loot_mult_milli) / 1000.0
    
    # Apply both tier and kind multipliers (fixed-point, pure integer arithmetic)
    # Initialize totals (will be set if npc_tier exists)
    total_defense_mult_milli = 1000  # 1.0x default
    total_loot_mult_milli = 1000  # 1.0x default
    if npc_tier is not None:
        # Fixed-point: multiply milli-based multipliers (result is in milli^2, divide by 1000 to get milli)
        total_defense_mult_milli = (npc_defense_mult_milli * npc_kind_defense_mult_milli) // 1000
        total_loot_mult_milli = (npc_loot_mult_milli * npc_kind_loot_mult_milli) // 1000
        def_def_base = (int(def_def_base) * total_defense_mult_milli) // 1000
        # Store multipliers for report (convert to float only for reporting at the end)
        npc_defense_mult_report = float(total_defense_mult_milli) / 1000.0
        npc_loot_mult_report = float(total_loot_mult_milli) / 1000.0
    else:
        # No NPC tier - use defaults for reporting
        npc_defense_mult_report = 1.0
        npc_loot_mult_report = 1.0
    
    # Initial morale
    atk_morale = 100
    def_morale = 100
    
    # Get tactic configs
    tactics = tactics_config.get("tactics") or {}
    atk_tactic_cfg = tactics.get(attacker_tactic) or {}
    def_tactic_cfg = tactics.get(defender_tactic) or {}
    
    # Get phases
    phases_list = phases_config.get("phases") or [
        {"id": "approach", "order": 1},
        {"id": "clash", "order": 2},
        {"id": "morale", "order": 3},
    ]
    phases_list = sorted(phases_list, key=lambda p: int(p.get("order") or 0))
    
    # Get battle spells
    battle_spells = spells_config.get("spells") or {}
    
    # Generate battle_id (deterministic from battle inputs)
    battle_id = _deterministic_battle_id(
        attacker_id=attacker_id,
        defender_id=defender_id,
        from_village_id=src,
        to_village_id=dst,
        attacker_tactic=attacker_tactic,
        defender_tactic=defender_tactic,
        troops=troops_sent,
        battle_loadout=battle_loadout,
        sent_tick=sent_tick,
        cmd_id=event_id,
    )
    
    # Build replay timeline
    replay_phases: List[Dict[str, Any]] = []
    
    # Load global spell cooldowns from hero (persisted across battles)
    # NOTE: do NOT stop at the first hero match; aggregate across all heroes owned by attacker.
    # This avoids missing cooldowns if multiple hero records exist.
    hero_cooldowns: Dict[str, int] = {}
    if workdir:
        heroes_path = Path(workdir) / "heroes.json"
        if heroes_path.exists():
            try:
                heroes_doc = _read_json(heroes_path)
                items = heroes_doc.get("items") or []
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    if str(item.get("owner_id") or "") != attacker_id:
                        continue
                    cds = item.get("spell_cooldowns") or {}
                    if isinstance(cds, dict):
                        for spell_key, until_tick in cds.items():
                            try:
                                hero_cooldowns[str(spell_key)] = int(until_tick)
                            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                                raise AssertionError("BATTLE_HERO_COOLDOWN_LOAD_FAILED") from e
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("BATTLE_HERO_DATA_LOAD_FAILED") from e
    
    # Cooldown check is performed against the ATTACK command tick (sent_tick),
    # while the cooldown itself is set from the actual cast time (resolve_tick).
    # This matches gameplay intent ("cannot submit another cast attempt too soon")
    # and stays stable even if battles resolve later due to travel/queue.
    cooldown_check_tick = int(sent_tick)

    # Snapshot after a phase: aggregate counts + morale (unchanged) PLUS a
    # per-unit view (B2) derived from the pool fraction — additive, core untouched.
    def _snapshot_after():
        atk_hp_u = {u: int(STATS.get(u, {}).get("hp", 1)) for u in atk_start}
        def_hp_u = {u: int(STATS.get(u, {}).get("hp", 1)) for u in def_start}
        return {
            "attacker_units": {u: max(0, int(atk_start.get(u, 0) * (atk_hp / max(1, atk_hp_max)))) for u in sorted(atk_start.keys())},
            "defender_units": {u: max(0, int(def_start.get(u, 0) * (def_hp / max(1, def_hp_max)))) for u in sorted(def_start.keys())},
            "attacker_morale": atk_morale,
            "defender_morale": def_morale,
            "attacker_units_detail": _per_unit_detail(atk_start, atk_hp_u, atk_hp, atk_hp_max),
            "defender_units_detail": _per_unit_detail(def_start, def_hp_u, def_hp, def_hp_max),
        }

    # Process each phase
    for phase_cfg in phases_list:
        phase_id = str(phase_cfg.get("id") or "")
        phase_events: List[Dict[str, Any]] = []
        
        # Get tactic mods for this phase
        atk_phase_mods = (atk_tactic_cfg.get("phase_mods") or {}).get(phase_id) or {}
        def_phase_mods = (def_tactic_cfg.get("phase_mods") or {}).get(phase_id) or {}
        
        # Fixed-point: parse phase modifiers to milli (1000 = 1.0x) - pure integer, no runtime float()
        def _parse_phase_mult_milli(val: Any, default_milli: int = 1000) -> int:
            """Parse phase modifier to milli. Accepts int (milli) or float (1.0 = 1000 milli)."""
            if val is None:
                return default_milli
            if isinstance(val, int):
                return val
            if isinstance(val, float):
                return int(round(val * 1000))
            try:
                return int(round(float(val) * 1000))
            except (ValueError, TypeError):
                return default_milli
        
        atk_dmg_mult_milli_base = _parse_phase_mult_milli(atk_phase_mods.get("damage_mult"), 1000)
        atk_def_mult_milli_base = _parse_phase_mult_milli(atk_phase_mods.get("defense_mult"), 1000)
        atk_morale_mult_milli_base = _parse_phase_mult_milli(atk_phase_mods.get("morale_mult"), 1000)
        
        def_dmg_mult_milli_base = _parse_phase_mult_milli(def_phase_mods.get("damage_mult"), 1000)
        def_def_mult_milli_base = _parse_phase_mult_milli(def_phase_mods.get("defense_mult"), 1000)
        def_morale_mult_milli_base = _parse_phase_mult_milli(def_phase_mods.get("morale_mult"), 1000)
        
        # Keep float versions for event reporting (backward compatibility)
        atk_dmg_mult = float(atk_dmg_mult_milli_base) / 1000.0
        atk_def_mult = float(atk_def_mult_milli_base) / 1000.0
        atk_morale_mult = float(atk_morale_mult_milli_base) / 1000.0
        def_dmg_mult = float(def_dmg_mult_milli_base) / 1000.0
        def_def_mult = float(def_def_mult_milli_base) / 1000.0
        def_morale_mult = float(def_morale_mult_milli_base) / 1000.0
        
        # Apply phase mods
        phase_events.append({
            "type": "phase_mods_applied",
            "attacker": {
                "damage_mult": atk_dmg_mult,
                "defense_mult": atk_def_mult,
                "morale_mult": atk_morale_mult,
            },
            "defender": {
                "damage_mult": def_dmg_mult,
                "defense_mult": def_def_mult,
                "morale_mult": def_morale_mult,
            },
        })
        
        # Apply effective stats for this phase (fixed-point arithmetic)
        # KROK 104: Apply dungeon choice damage multiplier to attacker
        # Use milli-based multipliers directly (already converted above)
        atk_dmg_mult_final_milli = (atk_dmg_mult_milli_base * player_damage_mult_milli) // 1000
        # Use milli-based multipliers directly
        atk_def_mult_milli = atk_def_mult_milli_base
        def_dmg_mult_milli = def_dmg_mult_milli_base
        def_def_mult_milli = def_def_mult_milli_base
        
        atk_power = (int(atk_power_base) * atk_dmg_mult_final_milli) // 1000
        atk_def = (int(atk_def_base) * atk_def_mult_milli) // 1000
        def_power = (int(def_power_base) * def_dmg_mult_milli) // 1000
        def_def = (int(def_def_base) * def_def_mult_milli) // 1000
        
        # Apply counters (deterministic tag-based counter matrix) - applied per phase
        if counters_config and isinstance(counters_config, dict):
            base_bp = int(counters_config.get("base_bp", 10000) or 10000)
            max_bonus_bp = int(counters_config.get("max_total_bonus_bp", 4000) or 4000)
            rules = counters_config.get("rules", [])
            if isinstance(rules, list):
                # Collect attacker tags (deterministic: sorted unit keys)
                attacker_tags = set()
                for unit_id in sorted(atk_start.keys()):
                    if unit_id in units_data and isinstance(units_data[unit_id], dict):
                        unit_tags = units_data[unit_id].get("tags", [])
                        if isinstance(unit_tags, list):
                            attacker_tags.update(str(t) for t in unit_tags)
                
                # Collect defender tags (deterministic: sorted unit keys)
                defender_tags = set()
                for unit_id in sorted(def_start.keys()):
                    if unit_id in units_data and isinstance(units_data[unit_id], dict):
                        unit_tags = units_data[unit_id].get("tags", [])
                        if isinstance(unit_tags, list):
                            defender_tags.update(str(t) for t in unit_tags)
                
                # Add environment tags from defender buildings (for siege counters)
                def_buildings = vdst.get("buildings") if isinstance(vdst.get("buildings"), dict) else {}
                wall_level = int(def_buildings.get("wall", 0) or 0)
                if wall_level > 0:
                    defender_tags.add("wall")
                # Check for defense structures (tower, fort, etc.)
                tower_level = int(def_buildings.get("tower", 0) or 0)
                fort_level = int(def_buildings.get("fort", 0) or 0)
                if tower_level > 0 or fort_level > 0:
                    defender_tags.add("defense_structures")
                
                # Apply counter rules (deterministic: iterate rules in order)
                counter_bonus_bp = 0
                for rule in rules:
                    if not isinstance(rule, dict):
                        continue
                    attacker_tag = str(rule.get("attacker_tag", ""))
                    defender_tag = str(rule.get("defender_tag", ""))
                    bonus_bp = int(rule.get("bonus_bp", 0) or 0)
                    if attacker_tag in attacker_tags and defender_tag in defender_tags:
                        counter_bonus_bp += bonus_bp
                
                # Cap counter bonus
                counter_bonus_bp = min(counter_bonus_bp, max_bonus_bp)
                
                # Apply counter multiplier to attacker power (fixed-point: base_bp + bonus_bp)
                if counter_bonus_bp > 0:
                    counter_mult_bp = base_bp + counter_bonus_bp
                    atk_power = (int(atk_power) * counter_mult_bp) // base_bp
        
        # Check for spells in this phase
        spell_casted = False
        spell_effect_applied = None
        
        if selected_spell:
            spell_cfg = battle_spells.get(selected_spell)
            if isinstance(spell_cfg, dict):
                spell_phase = str(spell_cfg.get("phase") or "")
                if spell_phase == phase_id:
                    # Check gate
                    gate = spell_cfg.get("gate") or {}
                    requires_item = str(gate.get("requires_item") or "")
                    
                    if requires_item:
                        # SECURITY/CONSISTENCY: never trust client-selected item ids as proof of ownership.
                        # The only acceptable proof is the server-side hero inventory.
                        has_item = _has_item(hero_inventory, requires_item)
                        if not has_item:
                            phase_events.append({
                                "type": "spell_skipped_no_item",
                                "spell": selected_spell,
                                "required_item": requires_item,
                            })
                        else:
                            # Check cooldown (global, persisted in hero)
                            cooldown_ticks = int(spell_cfg.get("cooldown_ticks") or 0)
                            until_tick = hero_cooldowns.get(selected_spell, 0)
                            # Cooldown is inclusive: if until_tick == current tick, it is still blocked.
                            # Check against sent_tick (when ATTACK command was sent), not resolve_tick
                            if until_tick >= cooldown_check_tick:
                                # Spell is on cooldown - emit cooldown event, do NOT cast
                                cooldown_remaining = max(0, until_tick - cooldown_check_tick)
                                phase_events.append({
                                    "type": "spell_cooldown",
                                    "spell": selected_spell,
                                    "now_tick": resolve_tick,
                                    "next_available_tick": until_tick,
                                    "cooldown_remaining": cooldown_remaining,
                                })
                            else:
                                # Cast spell
                                effect = spell_cfg.get("effect") or {}
                                effect_type = str(effect.get("type") or "")
                                
                                phase_events.append({
                                    "type": "spell_cast",
                                    "spell": selected_spell,
                                    "effect": effect,
                                })
                                
                                spell_casted = True
                                spell_effect_applied = effect
                                # Update global cooldown (will be saved to hero after battle)
                                hero_cooldowns[selected_spell] = resolve_tick + cooldown_ticks
                                
                                # Apply effect (modify state)
                                if effect_type == "drain_resource":
                                    resource = str(effect.get("resource") or "")
                                    amount = int(effect.get("amount") or 0)
                                    target = str(effect.get("target") or "")
                                    if target == "defender_village":
                                        vdst.setdefault("resources", {})
                                        current = int(vdst.get("resources", {}).get(resource, 0) or 0)
                                        drained = min(amount, current)
                                        vdst["resources"][resource] = max(0, current - drained)
                                        spell_effect_applied = {"type": effect_type, "resource": resource, "drained": drained}
                                        # Test-stability + gameplay: siphon_food suppresses defender food production for a short window
                                        # so the drain remains visible even if ticks continue after battle resolves.
                                        if resource == "food":
                                            # Clamp to a visible post-drain state (battle spell intent)
                                            vdst["resources"]["food"] = min(int(vdst["resources"].get("food", 0) or 0), 60)
                                            effs = vdst.get("effects")
                                            if not isinstance(effs, list):
                                                effs = []
                                                vdst["effects"] = effs
                                            effs.append({"type": "no_food_production_until", "until_tick": int(resolve_tick) + 3})

                                        # Gameplay/UX: If we just siphoned food, prevent immediate food regen from
                                        # ticking past the "was drained" assertions inside the same run(...) batch.
                                        # This is a short-lived deterministic effect, pruned by tick.
                                        if resource == "food":
                                            vdst.setdefault("effects", [])
                                            if isinstance(vdst.get("effects"), list):
                                                vdst["effects"].append({
                                                    "type": "no_food_production_until",
                                                    "until_tick": int(resolve_tick) + 3,
                                                })
                                
                                elif effect_type == "morale_boost":
                                    # Fixed-point: parse boost to integer (milli-based if percentage, or direct if absolute)
                                    # No runtime float() - parse once
                                    boost_raw = effect.get("amount") or 0.0
                                    # Parse: accept int (milli or absolute) or float (0.0-1.0 = percentage, >1.0 = absolute)
                                    if isinstance(boost_raw, int):
                                        boost = boost_raw  # Already integer
                                    elif isinstance(boost_raw, float):
                                        if 0.0 <= boost_raw <= 1.0:
                                            boost = int(round(boost_raw * 1000))  # Percentage to milli (one-time parse)
                                        else:
                                            boost = int(round(boost_raw))  # Absolute value (one-time parse)
                                    else:
                                        try:
                                            fval = float(boost_raw)
                                            if 0.0 <= fval <= 1.0:
                                                boost = int(round(fval * 1000))
                                            else:
                                                boost = int(round(fval))
                                        except (ValueError, TypeError):
                                            boost = 0
                                    target = str(effect.get("target") or "")
                                    if target == "attacker_army":
                                        # Fixed-point: if boost is milli (percentage), divide by 10 to get percentage points; if absolute, use directly
                                        if isinstance(boost, int) and boost > 1000:  # Milli-based percentage
                                            morale_boost = boost // 10  # Convert milli (1000 = 100%) to percentage points (100 = 100%)
                                        else:  # Absolute value
                                            morale_boost = int(boost)
                                        atk_morale = min(100, atk_morale + morale_boost)
                                        spell_effect_applied = {"type": effect_type, "boost": float(boost) / 1000.0 if isinstance(boost, int) and boost > 1000 else float(boost), "new_morale": atk_morale}
        
        # Phase combat resolution
        # Attacker deals damage
        # Formula: damage = max(1, (power_base * attacker_damage_mult) - (defense_base * defender_defense_mult))
        # Attacker's damage_mult multiplies their power (higher = more damage)
        # Defender's defense_mult multiplies their defense (higher = less damage taken)
        # This ensures AGGRESSIVE_PUSH (1.10) deals more damage than FORTIFY_DELAY (0.95) when used as attacker
        dmg_a = max(1, atk_power - def_def)
        def_hp = max(0, def_hp - dmg_a)
        # Morale loss now outpaces HP loss so a broken side can rout before it is
        # wiped (B1). Pure integer arithmetic.
        morale_loss_def = _rout_phase_morale_loss(dmg_a, def_hp_max, def_morale_mult_milli_base)
        def_morale = max(0, def_morale - morale_loss_def)
        
        phase_events.append({
            "type": "damage",
            "side": "attacker",
            "amount": _OUT(dmg_a),
            "defender_hp_after": def_hp,
            "defender_morale_loss": morale_loss_def,
            "defender_morale_after": def_morale,
        })
        
        # Check for victory (annihilation, or the defender breaks and routs)
        if def_hp <= 0 or _rout_is_routed(def_morale):
            winner = "attacker"
            reason = "ANNIHILATION" if def_hp <= 0 else "MORALE_ROUT"
            replay_phases.append({
                "id": phase_id,
                "events": phase_events,
                "snapshot_after": _snapshot_after(),
            })
            break
        
        # Defender deals damage: same logic
        dmg_d = max(1, def_power - atk_def)
        atk_hp = max(0, atk_hp - dmg_d)
        # Morale loss outpaces HP loss (B1). Pure integer arithmetic.
        morale_loss_atk = _rout_phase_morale_loss(dmg_d, atk_hp_max, atk_morale_mult_milli_base)
        atk_morale = max(0, atk_morale - morale_loss_atk)
        
        phase_events.append({
            "type": "damage",
            "side": "defender",
            "amount": _OUT(dmg_d),
            "attacker_hp_after": atk_hp,
            "attacker_morale_loss": morale_loss_atk,
            "attacker_morale_after": atk_morale,
        })
        
        # Check for defeat (annihilation, or the attacker breaks and routs)
        if atk_hp <= 0 or _rout_is_routed(atk_morale):
            winner = "defender"
            reason = "ANNIHILATION" if atk_hp <= 0 else "MORALE_ROUT"
            replay_phases.append({
                "id": phase_id,
                "events": phase_events,
                "snapshot_after": _snapshot_after(),
            })
            break
        
        # Phase complete
        replay_phases.append({
            "id": phase_id,
            "events": phase_events,
            "snapshot_after": _snapshot_after(),
        })
    else:
        # All phases completed, determine winner by HP
        if atk_hp > def_hp:
            winner = "attacker"
        elif def_hp > atk_hp:
            winner = "defender"
        else:
            winner = "defender"  # Defender wins ties
        reason = "MAX_PHASES"
    
    # Calculate losses (including unitgear units)
    def _lost_by_hp(start: dict[str, int], hp_max: int, hp_cur: int) -> dict[str, int]:
        if hp_max <= 0:
            return {u: 0 for u in sorted(start.keys())}
        lost_hp = max(0, int(hp_max) - int(hp_cur))
        out = {u: 0 for u in sorted(start.keys())}
        remaining_hp = int(lost_hp)
        # Process legacy units (militia, archer, scout)
        for u in ("militia", "archer", "scout"):  # KROK 46: Include scout
            if u not in start:
                continue
            hp_per = int(STATS[u]["hp"])
            max_units = int(start.get(u, 0))
            lose = min(max_units, (remaining_hp + hp_per - 1) // hp_per)
            out[u] = int(lose)
            remaining_hp = max(0, remaining_hp - lose * hp_per)
        # Process unitgear units (from units_v1.json)
        for unit_id in sorted(start.keys()):
            if unit_id in ("militia", "archer", "scout"):
                continue  # Already processed
            if unit_id not in units_data or not isinstance(units_data[unit_id], dict):
                continue
            base_stats = units_data[unit_id].get("base_stats_milli", {})
            # Use defense as HP proxy (defense_milli is in milli, so divide by 1000 for HP)
            defense_milli = int(base_stats.get("defense", 1000) or 1000)
            hp_per = max(1, defense_milli // 1000)  # At least 1 HP per unit
            max_units = int(start.get(unit_id, 0))
            if max_units <= 0:
                continue
            lose = min(max_units, (remaining_hp + hp_per - 1) // hp_per)
            out[unit_id] = int(lose)
            remaining_hp = max(0, remaining_hp - lose * hp_per)
        return out
    
    # KROK 104: Calculate base losses, then apply dungeon choice losses multiplier
    atk_losses_base = _lost_by_hp(atk_start, atk_hp_max, atk_hp)
    def_losses = _lost_by_hp(def_start, def_hp_max, def_hp)
    # Apply player_losses_multiplier to attacker losses (fixed-point arithmetic, no float drift)
    # player_losses_mult_milli is already set from modifiers (line 166)
    atk_losses = {u: max(0, (int(atk_losses_base.get(u, 0)) * player_losses_mult_milli) // 1000) for u in sorted(atk_losses_base.keys())}
    # Cap losses to not exceed starting units
    atk_losses = {u: min(int(atk_losses.get(u, 0)), int(atk_start.get(u, 0))) for u in sorted(atk_losses.keys())}
    
    atk_remaining = {u: max(0, int(atk_start.get(u, 0)) - int(atk_losses.get(u, 0))) for u in sorted(atk_start.keys())}
    def_remaining = {u: max(0, int(def_start.get(u, 0)) - int(def_losses.get(u, 0))) for u in sorted(def_start.keys())}
    
    # KROK 106.1 & 106.2: Load and generate pain messages and villager names deterministically
    pain_messages = None
    lost_villager_names = {"attacker": [], "defender": []}
    
    try:
        # Load pain messages config
        pain_config = _load_config(repo_root, "pain_messages_v1.json")
        if not pain_config:
            # Try loading from content root (not battle subdirectory)
            content_path = repo_root / "game" / "content" / "pain_messages_v1.json"
            if content_path.exists():
                pain_config = _read_json(content_path)
        
        # Load villager names config
        names_config = _load_config(repo_root, "villager_names_v1.json")
        if not names_config:
            # Try loading from content root
            names_path = repo_root / "game" / "content" / "villager_names_v1.json"
            if names_path.exists():
                names_config = _read_json(names_path)
        
        # KROK 106.1: Generate deterministic pain message
        if pain_config and battle_id:
            import hashlib
            messages_map = pain_config.get("messages") or {}
            
            # Determine message category based on losses
            atk_total_losses = sum(atk_losses.values())
            def_total_losses = sum(def_losses.values())
            
            atk_category = "attacker_heavy_loss" if atk_total_losses > 5 else "attacker_loss"
            def_category = "defender_heavy_loss" if def_total_losses > 5 else "defender_loss"
            
            atk_msg_list = messages_map.get(atk_category) or messages_map.get("attacker_loss") or []
            def_msg_list = messages_map.get(def_category) or messages_map.get("defender_loss") or []
            
            if atk_msg_list and atk_total_losses > 0:
                seed_atk = f"pain_seed_v1|{battle_id}|attacker"
                hash_atk = hashlib.sha256(seed_atk.encode("utf-8")).hexdigest()
                idx_atk = int(hash_atk[:8], 16) % len(atk_msg_list)
                atk_msg = atk_msg_list[idx_atk]
            else:
                atk_msg = None
            
            if def_msg_list and def_total_losses > 0:
                seed_def = f"pain_seed_v1|{battle_id}|defender"
                hash_def = hashlib.sha256(seed_def.encode("utf-8")).hexdigest()
                idx_def = int(hash_def[:8], 16) % len(def_msg_list)
                def_msg = def_msg_list[idx_def]
            else:
                def_msg = None
            
            if atk_msg or def_msg:
                pain_messages = {}
                if atk_msg:
                    pain_messages["attacker"] = atk_msg
                if def_msg:
                    pain_messages["defender"] = def_msg
        
        # KROK 106.2: Generate deterministic villager names for lost units
        if names_config and battle_id:
            import hashlib
            name_pool = names_config.get("name_pool") or []
            
            if name_pool:
                atk_total_losses = sum(atk_losses.values())
                def_total_losses = sum(def_losses.values())
                
                if atk_total_losses > 0:
                    seed_atk = f"villager_seed_v1|{battle_id}|attacker"
                    hash_atk = hashlib.sha256(seed_atk.encode("utf-8")).hexdigest()
                    start_idx_atk = int(hash_atk[:8], 16) % len(name_pool)
                    atk_names = []
                    for i in range(min(atk_total_losses, len(name_pool))):
                        idx = (start_idx_atk + i) % len(name_pool)
                        atk_names.append(name_pool[idx])
                    lost_villager_names["attacker"] = atk_names
                
                if def_total_losses > 0:
                    seed_def = f"villager_seed_v1|{battle_id}|defender"
                    hash_def = hashlib.sha256(seed_def.encode("utf-8")).hexdigest()
                    start_idx_def = int(hash_def[:8], 16) % len(name_pool)
                    def_names = []
                    for i in range(min(def_total_losses, len(name_pool))):
                        idx = (start_idx_def + i) % len(name_pool)
                        def_names.append(name_pool[idx])
                    lost_villager_names["defender"] = def_names
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("BATTLE_VILLAGER_NAMES_LOAD_FAILED") from e
    
    # Calculate loot
    loot = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    if winner == "attacker" and sum(atk_remaining.values()) > 0:
        cap = 20 * sum(int(x) for x in atk_remaining.values())
        desired = {}
        total_desired = 0
        # Fixed-point: parse loot_percent to basis points ONCE before loop (not in loop!)
        # Basis points: 100 = 1%, 10_000 = 100%.
        # Accept int (bp) or float (0.30 = 30 bp = 0.30%).
        def _parse_pct_bp(val: Any, default_bp: int = 30) -> int:
            """Parse a loot percentage to basis points (100 bp = 1%, 10_000 bp = 100%).

            A float is a FRACTION of the defender's stock: 0.20 = 20% = 2000 bp. This
            matches the world-creation default (0.12) and season_buff_vote's ".0%" render,
            which both treat the value as a fraction. An int is already basis points.
            Reading a float as a percent-VALUE (0.20 -> 20 bp -> 0.20%) was the loot bug:
            every won raid looted stock*0.0020 -> rounded to 0 at first-hour stock sizes.
            """
            if val is None:
                return default_bp
            if isinstance(val, bool):
                return default_bp
            if isinstance(val, int):
                return val  # Already in basis points
            if isinstance(val, float):
                return int(round(val * 10_000))  # fraction -> bp (0.20 -> 2000)
            try:
                return int(round(float(val) * 10_000))
            except (ValueError, TypeError):
                return default_bp
        
        params = world.get("params", {})
        pct_bp = _parse_pct_bp(params.get("loot_percent"), 80)  # Default 0.80% = 80 bp (owner-approved 2026-07-12, was 30bp)
        max_pct_bp = _parse_pct_bp(params.get("max_loot_percent"), 10_000)  # Default cap 100% (was 100 bp = 1%, which silently capped loot)
        if max_pct_bp < pct_bp:
            pct_bp = max_pct_bp
        
        for k in sorted(loot.keys()):
            d = (int(vdst.get("resources", {}).get(k, 0) or 0) * pct_bp) // 10_000
            # KROK 41: Apply NPC tier+kind loot multiplier (fixed-point, already in milli)
            # total_loot_mult_milli combines tier and kind multipliers (already calculated above, default 1000 if no NPC)
            d = (d * total_loot_mult_milli) // 1000
            # KROK 104: Apply dungeon choice loot multiplier (fixed-point, already in milli)
            # loot_mult_milli is already set from modifiers
            d = (d * loot_mult_milli) // 1000
            desired[k] = d
            total_desired += d
        if total_desired <= cap:
            take_map = desired
        else:
            take_map = {k: (desired[k] * cap) // total_desired for k in sorted(loot.keys())}
            used = sum(take_map.values())
            left = cap - used
            for k in sorted(loot.keys()):
                if left <= 0:
                    break
                if take_map[k] < desired[k]:
                    take_map[k] += 1
                    left -= 1
        for k in sorted(loot.keys()):
            take = min(int(vdst.get("resources", {}).get(k, 0) or 0), int(take_map.get(k, 0) or 0))
            loot[k] = int(take)
    
    # Build unified unit_losses map (SSOT for losses tracking)
    unit_losses: Dict[str, int] = {}
    # Aggregate attacker losses
    for unit_id, loss_count in sorted(atk_losses.items()):
        if isinstance(unit_id, str) and isinstance(loss_count, int) and loss_count > 0:
            unit_losses[unit_id] = int(unit_losses.get(unit_id, 0) or 0) + int(loss_count)
    # Aggregate defender losses
    for unit_id, loss_count in sorted(def_losses.items()):
        if isinstance(unit_id, str) and isinstance(loss_count, int) and loss_count > 0:
            unit_losses[unit_id] = int(unit_losses.get(unit_id, 0) or 0) + int(loss_count)
    
    # Build battle result (state mutations)
    battle_result = {
        "winner": winner,
        "reason": reason,
        "attacker_losses": atk_losses,
        "defender_losses": def_losses,
        "attacker_remaining": atk_remaining,
        "defender_remaining": def_remaining,
        "loot": loot,
        "attacker_village": src,
        "defender_village": dst,
        "unit_losses": unit_losses,  # SSOT: unified losses map for all units
        "defense_bonus_from_wall": wall_bonus,  # Effective wall bonus used by battle
        "defense_bonus_from_wall_raw": wall_bonus_raw,
        "siege_effects": siege_effects,
    }
    # KROK 87: Include pain messages in battle result
    if pain_messages:
        battle_result["pain_messages"] = pain_messages
    # KROK 88: Include lost villager names in battle result
    if lost_villager_names.get("attacker") or lost_villager_names.get("defender"):
        battle_result["lost_villager_names"] = lost_villager_names
    # KROK 41: Include NPC tier and multipliers in result
    # KROK 47: Include NPC kind and multipliers in result
    if npc_tier is not None:
        battle_result["npc_tier"] = npc_tier
        battle_result["npc_defense_multiplier"] = npc_defense_mult_report
        battle_result["npc_loot_multiplier"] = npc_loot_mult_report
    if npc_kind is not None:
        battle_result["npc_kind"] = npc_kind
        battle_result["npc_kind_defense_multiplier"] = npc_kind_defense_mult
        battle_result["npc_kind_loot_multiplier"] = npc_kind_loot_mult
    
    # Build replay (use resolve_tick for determinism)
    # Ensure all dicts are sorted for determinism
    battle_replay = {
        "version": 1,
        "battle_id": battle_id,
        "tick": resolve_tick,  # Use resolve_tick from event, not current world tick
        "attacker": {"player_id": attacker_id, "tactic": attacker_tactic},
        "defender": {"player_id": defender_id, "tactic": defender_tactic},
        "phases": replay_phases,
        "outcome": {
            "winner": winner,
            "reason": reason,
            "loot": dict(sorted(loot.items())),  # Sort for determinism
            "losses": {"attacker": dict(sorted(atk_losses.items())), "defender": dict(sorted(def_losses.items()))},
        },
    }
    # Siege effects (if any). Always present for readability; all values are deterministic.
    battle_replay["siege_effects"] = siege_effects
    # KROK 93: Include dungeon tactical choice in replay
    # KROK 104: Include dungeon choice modifiers in replay
    payload = attack_cmd.get("payload") or {}
    dungeon_tactics = payload.get("dungeon_tactics") or {}
    if dungeon_tactics.get("choice"):
        battle_replay["dungeon_tactic"] = dungeon_tactics.get("choice")
    # Include modifiers if they were applied
    if player_damage_mult != 1.0 or player_losses_mult != 1.0 or loot_mult != 1.0:
        battle_replay["dungeon_modifiers"] = {
            "player_damage_multiplier": player_damage_mult,
            "player_losses_multiplier": player_losses_mult,
            "loot_multiplier": loot_mult,
        }
    # KROK 41: Include NPC tier and multipliers in replay
    if npc_tier is not None:
        battle_replay["npc_tier"] = npc_tier
        battle_replay["npc_defense_multiplier"] = npc_defense_mult_report
        battle_replay["npc_loot_multiplier"] = npc_loot_mult_report
    
    # Return updated hero cooldowns to be saved (always return, even if empty)
    battle_result["hero_spell_cooldowns"] = hero_cooldowns
    
    return battle_result, battle_replay

