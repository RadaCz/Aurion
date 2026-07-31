"""Dungeon Raid System (KROK 69-70): 3-room combat encounters with choice modifiers.

Dungeon run = 3 rooms
Each room = flavor text + 1 combat encounter + 1 tactical choice.

Choices (canonical): breach / hold / gamble.
Legacy client values are mapped:
  cautious -> hold
  balanced -> hold
  brutal   -> breach

Uses existing battle engine (resolve_battle_v1).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps
from game.mvp.battle_v1 import resolve_battle_v1
from game.world.map_generator import get_tile


def _read_json(path: Path, default: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Read JSON file.

    Deterministic + fail-closed:
    - If file does not exist, returns provided default (or {} when default is None).
    - If parsed JSON is not a dict, returns default (or {}).
    """
    if not path.exists():
        return dict(default) if isinstance(default, dict) else {}
    with open(path, "r", encoding="utf-8") as f:
        obj = json.load(f)
    if not isinstance(obj, dict):
        return dict(default) if isinstance(default, dict) else {}
    return obj


def _read_loot_tables(repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "content" / "loot_tables_v1.json"
    if not p.exists():
        return {}
    obj = _read_json(p)
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "loot_tables_v1":
        return {}
    return obj


def _read_gear_drop_tables(repo_root: Path) -> Dict[str, Any]:
    """Read gear drop tables.

    Deterministic + fail-closed:
    - missing/invalid file -> {}
    - schema mismatch -> {}
    """
    p = repo_root / "game" / "content" / "gear_drop_tables_v1.json"
    if not p.exists():
        return {}
    obj = _read_json(p)
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "gear_drop_tables_v1":
        return {}
    return obj


def _pick_weighted_key(*, weights: Dict[str, int], roll_int: int) -> str:
    # Deterministic weighted pick. Fail-closed: empty weights -> AssertionError.
    if not isinstance(weights, dict) or len(weights) == 0:
        raise AssertionError("LOOT_TABLE_EMPTY_WEIGHTS")
    items = []
    total = 0
    for k, w in sorted(weights.items(), key=lambda kv: str(kv[0])):
        wi = int(w) if isinstance(w, int) else 0
        if wi > 0:
            items.append((str(k), wi))
            total += wi
    if total <= 0:
        raise AssertionError("LOOT_TABLE_TOTAL_WEIGHT_NONPOSITIVE")
    pick = int(roll_int) % total
    acc = 0
    for k, wi in items:
        acc += wi
        if pick < acc:
            return k
    # Should be unreachable
    raise AssertionError("LOOT_TABLE_PICK_FAILED")


def _pick_hero_gear_drop_from_loot_table(
    *,
    repo_root: Path,
    tier: int,
    roll_hex: str,
    gear_templates: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    # Preferred: gear_drop_tables_v1.json (content-driven balancing). Fallback: loot_tables_v1.json.
    gdt = _read_gear_drop_tables(repo_root)
    if isinstance(gdt.get("hero_gear_drops"), dict):
        hero = gdt.get("hero_gear_drops")
    else:
        loot = _read_loot_tables(repo_root)
        hero = loot.get("hero_gear_drops") if isinstance(loot.get("hero_gear_drops"), dict) else {}
    dtt = hero.get("dungeon_tier_tables") if isinstance(hero.get("dungeon_tier_tables"), dict) else {}
    table = dtt.get(str(int(tier))) if isinstance(dtt, dict) else None
    if not isinstance(table, dict):
        return None
    rw = table.get("rarity_weights") if isinstance(table.get("rarity_weights"), dict) else {}
    roll_int = int(str(roll_hex)[:8], 16)
    rarity = _pick_weighted_key(weights=rw, roll_int=roll_int)
    pool = [g for g in gear_templates if isinstance(g, dict) and str(g.get("rarity") or "") == str(rarity)]
    if len(pool) == 0:
        return None
    # Second-stage deterministic pick using next bytes.
    roll2 = int(str(roll_hex)[8:16], 16) if len(str(roll_hex)) >= 16 else roll_int
    pool_sorted = sorted(pool, key=lambda g: str(g.get("id") or ""))
    return pool_sorted[roll2 % len(pool_sorted)]

def _write_json(path: Path, data: Any) -> None:
    """Write JSON file using canonical_dumps for determinism."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(data) + "\n", encoding="utf-8")


def _new_id(prefix: str, seed: str, tick: int, offset: int) -> str:
    """Generate deterministic ID."""
    import hashlib
    s = f"{seed}_{tick}_{offset}"
    h = hashlib.sha256(s.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{tick}_{h}"


def read_dungeon_run(workdir: str, player_id: str, x: int, y: int) -> Optional[Dict[str, Any]]:
    """Pure read: return the player's dungeon run at (x, y), or None.

    Never creates a run, never resets FAILED state, never consumes a key,
    never writes any file. This is the ONLY function read routes may use
    (D1.2.1: GET /api/game/dungeon_run must be read-only).
    """
    runs_file = Path(workdir) / "dungeon_runs.json"
    if not runs_file.exists():
        return None
    runs_doc = _read_json(runs_file)
    runs = runs_doc.get("runs") if isinstance(runs_doc, dict) else {}
    if not isinstance(runs, dict):
        return None
    for _rid, run in sorted(runs.items(), key=lambda kv: str(kv[0])):
        if (isinstance(run, dict)
                and str(run.get("player_id") or "") == str(player_id)
                and int(run.get("x") or 0) == int(x)
                and int(run.get("y") or 0) == int(y)):
            return run
    return None


def get_or_create_dungeon_run(workdir: str, player_id: str, x: int, y: int, world_seed: str = "1", command_id: str = "") -> Optional[Dict[str, Any]]:
    """Get or create dungeon run state (COMMAND-side only).

    Creating a run (or resetting a FAILED run) consumes the tier key under
    pve.require_dungeon_key — callers must have validated the command first.
    Only accepted DUNGEON_RAID execution may call this; read routes must use
    read_dungeon_run().
    """
    wd = Path(workdir)
    from game.world.map_poi_resolver_v1 import PoiResolverContext

    poi_ctx = PoiResolverContext.from_workdir(workdir)
    runs_file = wd / "dungeon_runs.json"
    
    if runs_file.exists():
        runs_doc = _read_json(runs_file)
    else:
        runs_doc = {"schema": "dungeon_runs_v1", "runs": {}}
    
    runs = runs_doc.get("runs") or {}
    if not isinstance(runs, dict):
        runs = {}
    
    # KROK 80: Find existing run for this player + location
    # Reset policy: FAILED runs can be retried (no cooldown for now, but status is reset)
    # CLEARED runs remain until end of week/season
    run_id = None
    # Key-gated dungeons (WORLD profile): key must be consumed once when a run starts.
    from game.mvp.world_config import load_world_config
    cfg = load_world_config(workdir)
    pve_cfg = cfg.get("pve") if isinstance(cfg, dict) else {}
    require_key = bool(pve_cfg.get("require_dungeon_key", False))

    for rid, run in runs.items():
        if (isinstance(run, dict) and 
            str(run.get("player_id") or "") == str(player_id) and
            int(run.get("x") or 0) == int(x) and
            int(run.get("y") or 0) == int(y)):
            status = str(run.get("status") or "")
            if status == "CLEARED":
                # KROK 80: CLEARED remains until end of week/season (no reset)
                run_id = rid
                break
            elif status == "FAILED":
                # KROK 80: FAILED runs can be retried - reset to ACTIVE with room 1
                run_id = rid
                runs[rid]["status"] = "ACTIVE"
                runs[rid]["room"] = 1
                runs[rid]["modifiers"] = []
                runs[rid].pop("key_consumed", None)
                if require_key:
                    _consume_dungeon_key(workdir, player_id=str(player_id), tier=int(run.get("tier") or 1))
                    runs[rid]["key_consumed"] = True
                runs_doc["runs"] = runs
                _write_json(runs_file, runs_doc)
                break
            elif status == "ACTIVE":
                run_id = rid
                break
    
    if run_id:
        return runs[run_id]
    
    # Create new run
    # Use command_id if provided for deterministic run_id, otherwise generate
    if command_id:
        run_id = str(command_id)
    else:
        run_id = f"run_{player_id}_{x}_{y}"
    tile = get_tile(x, y, str(world_seed), poi_context=poi_ctx)
    poi = tile.get("poi") if isinstance(tile, dict) else None
    tier = int(poi.get("tier") or 1) if isinstance(poi, dict) else 1
    poi_id = f"dng_{x}_{y}"

    if require_key:
        _consume_dungeon_key(workdir, player_id=str(player_id), tier=int(tier))
    
    # Load world to get current tick for started_tick
    world_path = wd / "world.json"
    world_doc = _read_json(world_path, {"schema": "world_v0", "tick": 0})
    current_tick = int(world_doc.get("tick") or 0)
    
    new_run = {
        "run_id": run_id,
        "player_id": str(player_id),
        "poi_id": poi_id,
        "x": int(x),
        "y": int(y),
        "tier": tier,
        "room": 1,
        "modifiers": [],
        "status": "ACTIVE",
        "key_consumed": bool(require_key),
        "started_tick": int(current_tick),
        "ended_tick": None,
        "event_id": None,
        "winner": None,
        "outcome": None,
        "cooldown_until_tick": None,  # Cooldown after CLEARED/FAILED
        "rewards": {}  # Rewards from dungeon clear
    }
    
    # Track PvE state machine
    try:
        from .pve_state_machine import PvEStateMachine, PvEActivityType
        sm = PvEStateMachine(PvEActivityType.DUNGEON, run_id)
        # IMPORTANT: do NOT embed the run dict into state machine payload.
        # It would create a self-referential structure once pve_state is stored on the run.
        sm.start({"run_id": str(run_id), "tier": int(tier), "tick": 0})
        new_run["pve_state"] = sm.to_dict()
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("DUNGEON_RAID_PVE_STATE_FAILED") from e
    
    runs[run_id] = new_run
    runs_doc["runs"] = runs
    _write_json(runs_file, runs_doc)
    
    return new_run


def _consume_dungeon_key(workdir: str, *, player_id: str, tier: int) -> None:
    """Consume one dungeon key for the given tier (fail-closed)."""
    t = int(tier)
    if t <= 0:
        raise AssertionError("DUNGEON_TIER_INVALID")
    key_id = f"key/dungeon_t{t}"
    from game.mvp.items import spend_items
    res = spend_items(workdir=str(workdir), player_id=str(player_id), items={key_id: 1})
    if not bool(res.get("ok")):
        raise AssertionError("DUNGEON_KEY_MISSING")
    # OPS audit (bounded)
    _append_ops_audit(str(workdir), {
        "type": "DUNGEON_KEY_CONSUMED",
        "player_id": str(player_id),
        "key_id": key_id,
    })


def _append_ops_audit(workdir: str, rec: Dict[str, Any], keep_last: int = 2000) -> None:
    ops = Path(workdir) / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "dungeon_key_audit.jsonl"
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(rec) + "\n")
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return
    if len(lines) <= int(keep_last):
        return
    p.write_text("\n".join(lines[-int(keep_last):]) + "\n", encoding="utf-8")


def update_dungeon_run(workdir: str, run: Dict[str, Any], choice: str, room: int, status: str, *, tick: Optional[int] = None, event_id: Optional[str] = None, winner: Optional[str] = None, rewards: Optional[Dict[str, Any]] = None, gear_bonus: Optional[Dict[str, Any]] = None, squad: Optional[Dict[str, Any]] = None) -> None:
    """Update dungeon run state (SSOT: dungeon_runs.json).
    
    Args:
        workdir: game workdir path
        run: run dict from get_or_create_dungeon_run
        choice: tactical choice (breach/hold/gamble)
        room: current room number
        status: run status (ACTIVE/CLEARED/FAILED)
        tick: current tick (for ended_tick when status is CLEARED/FAILED)
        event_id: battle event ID (for linking to report)
        winner: battle winner (attacker/defender)
        rewards: rewards dict (resources, keys, gear_shards) when status is CLEARED
    """
    wd = Path(workdir)
    runs_file = wd / "dungeon_runs.json"
    
    if runs_file.exists():
        runs_doc = _read_json(runs_file)
    else:
        runs_doc = {"schema": "dungeon_runs_v1", "runs": {}}
    
    runs = runs_doc.get("runs") or {}
    if not isinstance(runs, dict):
        runs = {}
    run_id = run.get("run_id")
    
    if run_id and run_id in runs:
        runs[run_id]["room"] = int(room)
        runs[run_id]["status"] = str(status)
        if choice:
            # Add modifier based on choice
            modifiers = runs[run_id].get("modifiers") or []
            if not isinstance(modifiers, list):
                modifiers = []
            modifiers.append(str(choice))
            runs[run_id]["modifiers"] = modifiers
        
        # SSOT fields: update ended_tick, event_id, winner, outcome when run completes
        if status in ("CLEARED", "FAILED"):
            if tick is not None:
                runs[run_id]["ended_tick"] = int(tick)
                # Set cooldown: 24 hours (1440 ticks at 1 tick/minute) after completion
                cooldown_ticks = 1440
                runs[run_id]["cooldown_until_tick"] = int(tick) + cooldown_ticks
            if event_id is not None:
                runs[run_id]["event_id"] = str(event_id)
            if winner is not None:
                runs[run_id]["winner"] = str(winner)
                # Set outcome based on status and winner
                if status == "CLEARED":
                    runs[run_id]["outcome"] = "win"
                elif status == "FAILED":
                    runs[run_id]["outcome"] = "loss"
            # Store rewards in state when dungeon is cleared
            if status == "CLEARED" and rewards is not None:
                runs[run_id]["rewards"] = rewards
        # D2: persist the last battle's authoritative gear contribution so the
        # dungeon report feed can explain it to the player.
        if gear_bonus is not None:
            runs[run_id]["gear_bonus"] = {
                "damage_bonus_pct": int(gear_bonus.get("damage_bonus_pct") or 0),
                "items": list(gear_bonus.get("items") or []),
            }
        # D3: persist the last battle's squad snapshot (gear delta + survivors)
        # so the dungeon report feed explains the squad-gear contribution.
        if squad is not None:
            runs[run_id]["squad"] = {
                "gear_delta": dict(squad.get("gear_delta") or {}),
                "survivors": dict(squad.get("survivors") or {}),
                "unit_counts": dict(squad.get("unit_counts") or {}),
            }
    
    # Ensure deterministic ordering: sort runs dict keys
    runs_sorted = {k: runs[k] for k in sorted(runs.keys())}
    runs_doc["runs"] = runs_sorted
    _write_json(runs_file, runs_doc)


def _load_dungeon_rooms_config(repo_root: Path) -> Dict[str, Any]:
    """KROK 83: Load dungeon rooms from content registry."""
    config_path = repo_root / "game" / "content" / "dungeon_rooms_v1.json"
    if not config_path.exists():
        return {}
    try:
        return _read_json(config_path)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}


def get_room_flavor_text(room: int, archetype: str = "ruins", repo_root: Optional[Path] = None) -> str:
    """KROK 84: Get flavor text for room from content registry.
    
    KROK 109: Room pacing - select room based on room number (1=low, 2=medium, 3=boss).
    """
    room_num = int(room)
    if repo_root:
        config = _load_dungeon_rooms_config(repo_root)
        rooms = config.get("rooms") or {}
        
        # KROK 109: Try exact match first (format: {archetype}_r{room_num:02d})
        room_id = f"{archetype}_r{room_num:02d}"
        room_data = rooms.get(room_id)
        
        # If not found, try to find room matching difficulty for this room number
        if not isinstance(room_data, dict):
            target_difficulty = "low" if room_num <= 1 else ("medium" if room_num == 2 else "boss")
            for rid, rdata in rooms.items():
                if isinstance(rdata, dict):
                    r_arch = str(rdata.get("archetype") or "")
                    r_diff = str(rdata.get("difficulty") or "")
                    r_num = int(rdata.get("room_number") or 0)
                    if r_arch == archetype and r_diff == target_difficulty and r_num == room_num:
                        room_data = rdata
                        break
        
        if isinstance(room_data, dict):
            flavor = room_data.get("flavor_text")
            if flavor:
                return str(flavor)
    
    # Fallback to hardcoded if content registry not available
    texts = {
        1: "You enter the first chamber. Shadows dance on the walls.",
        2: "The second room is larger. Ancient runes glow faintly.",
        3: "The final chamber. A massive door blocks your path."
    }
    return texts.get(int(room), "You explore deeper into the dungeon.")


def create_dungeon_enemy_squad(tier: int, room: int, archetype: str = "ruins", repo_root: Optional[Path] = None) -> Dict[str, int]:
    """Enemy squad for a dungeon room — calibrated 2026-07-20 (P10 step 4),
    archetype-varied by D-dungeons (2026-07-29 owner brief).

    Baseline "ruins" preserves the P10 calibration exactly (a shipped
    balance point that clears with the intended corridor party). Other
    archetypes shift the militia/archer RATIO so player build choice
    matters: a swarm dungeon punishes low damage; a dragon dungeon
    punishes low HP; a tower punishes low HP with ranged burst. That
    mechanical tension is what makes dungeon variety feel real, not
    cosmetic — different builds fit different archetypes.

    Composition family (all counts scale with tier + room number):
      * ruins    — balanced baseline (P10 calibration, unchanged).
      * tower    — ranged emphasis. Fewer melee, MORE archers → high
                   burst damage per volley → punishes low HP.
      * cave     — melee swarm. Militia-heavy, zero archers → punishes
                   low damage (lots of bodies to grind through).
      * beastden — heavy swarm. Even more militia → punishes low damage
                   more sharply than cave; rewards damage gear/perks.
      * crypt    — mid-balanced. Slightly more of both militia + archer
                   than ruins — the "everything works, nothing shines"
                   middle-of-the-road tier.
      * dragon   — few high-attack. Pure archers (att 3.0 = highest in
                   game) with almost no militia → very high per-volley
                   damage; a party without hp/loss buffer takes brutal
                   losses. Rewards warden/tank build.

    Tier scaling is intentionally consistent across archetypes so tier
    remains the primary difficulty axis; archetype is the SECONDARY
    tension that steers build choice within a tier. Ruins T1r1 stays at
    the shipped 6m/2a — regression tests pin this exact value.
    """
    room_num = max(1, int(room))
    t = int(tier)
    arch = str(archetype or "ruins").lower()
    if arch == "tower":
        # Ranged emphasis: fewer bodies, more archers.
        return {"militia": int(2 + t + room_num), "archer": int(2 + t * 2 + room_num)}
    if arch == "cave":
        # Melee swarm, no archers.
        return {"militia": int(5 + t * 3 + room_num), "archer": 0}
    if arch == "beastden":
        # Heavier swarm than cave.
        return {"militia": int(7 + t * 3 + room_num), "archer": 0}
    if arch == "crypt":
        # Balanced tuned — slightly higher militia + archer than ruins.
        return {"militia": int(4 + t * 2 + room_num), "archer": int(2 + t)}
    if arch == "dragon":
        # Few high-attack. Pure archers (att 3.0 = highest att in game).
        # A party without hp/loss buffer eats brutal damage per volley.
        return {"militia": 0, "archer": int(4 + t * 2 + room_num)}
    # Default = "ruins" baseline (P10 calibration).
    # Tier 1 tutorial (Phase 2 v4, 2026-07-31): the room's tiered cavalry
    # arrives via `create_dungeon_enemy_gear`; base troops carry the militia
    # anchor. Sized so 8 bare militia FAIL (no counter) and a spear-geared
    # corridor (3 militia + 5 spear_t1) CLEARS via `anti_cav` counter fire.
    if t == 1:
        return {"militia": int(1 + room_num)}
    return {"militia": int(3 + t * 2 + room_num), "archer": int(1 + t)}


def create_dungeon_enemy_gear(tier: int, room: int, archetype: str = "ruins") -> Dict[str, int]:
    """Enemy militia_gear for a dungeon room — non-legacy (tiered) NPC units.

    battle_v1's `normalize_stack` only accepts legacy unit keys (militia,
    archer, scout) in a village's `troops` dict; tiered units (spear_t1,
    light_cav_t1, ...) reach the fight through `militia_gear` promotion.
    NPCs use the same channel so their rooms can carry role identity —
    e.g. tier 1 ruins mixes militia (in troops) + light_cav_t1 (via
    unitgear) so the player's spear_t1 `anti_cav` counter is the deciding
    factor between a bare militia party and a spear-geared corridor.

    Phase 2 v4 (2026-07-31, owner brief): tutorial teaches RPS from step
    one. Room 1 defenders are counter-material for spear (cavalry); bare
    militia has no counter and loses via raw stats, a spear-geared
    corridor party's anti_cav counter tips the trade.

    Returns {} for archetypes/tiers with no tiered NPC units — battle
    then runs on legacy troops alone (unchanged pre-Phase-2-v4 behavior).
    """
    room_num = max(1, int(room))
    t = int(tier)
    arch = str(archetype or "ruins").lower()
    if arch == "ruins" and t == 1:
        # RPS tutorial (Phase 2 v4, 2026-07-31): cavalry defenders shrink
        # room-by-room (r1=6, r2=5, r3=4) so the `anti_cav` counter is
        # decisive in room 1 and progressively less so as the militia
        # anchor grows. Probed live: 8 bare militia FAIL room 1 (no
        # counter → dies to raw cav stats), a spear-geared corridor
        # (3 militia + 5 spear_t1) CLEARS all three rooms in one pass.
        return {"unitgear/light_cav_t1": max(0, int(7 - room_num))}
    return {}


def apply_choice_modifiers(choice: str, battle_payload: Dict[str, Any]) -> Dict[str, Any]:
    """KROK 93: Apply dungeon tactical choice modifiers to battle payload.
    
    Dungeon tactical choices (separate from PvP tactics):
    - Breach: higher damage, higher losses
    - Hold: lower losses, longer fight
    - Gamble: critical risk, big reward
    
    Legacy choices (for backward compatibility):
    - Cautious: enemy dmg -10%, loot -10%
    - Balanced: no change
    - Brutal: player dmg +15%, player losses +15%
    """
    modifiers = battle_payload.get("modifiers") or {}
    dungeon_tactics = battle_payload.get("dungeon_tactics") or {}
    
    # KROK 93: New dungeon tactical choices
    if choice == "breach":
        modifiers["player_damage_multiplier"] = modifiers.get("player_damage_multiplier", 1.0) * 1.2
        modifiers["player_losses_multiplier"] = modifiers.get("player_losses_multiplier", 1.0) * 1.2
        dungeon_tactics["choice"] = "breach"
    elif choice == "hold":
        modifiers["player_losses_multiplier"] = modifiers.get("player_losses_multiplier", 1.0) * 0.8
        modifiers["fight_duration_multiplier"] = 1.2
        dungeon_tactics["choice"] = "hold"
    elif choice == "gamble":
        modifiers["player_damage_multiplier"] = modifiers.get("player_damage_multiplier", 1.0) * 1.5
        modifiers["player_losses_multiplier"] = modifiers.get("player_losses_multiplier", 1.0) * 1.5
        modifiers["loot_multiplier"] = modifiers.get("loot_multiplier", 1.0) * 1.3
        modifiers["critical_chance"] = 0.2
        dungeon_tactics["choice"] = "gamble"
    # Legacy choices
    elif choice == "cautious":
        modifiers["enemy_damage_multiplier"] = 0.9
        modifiers["loot_multiplier"] = 0.9
        dungeon_tactics["choice"] = "cautious"
    elif choice == "brutal":
        modifiers["player_damage_multiplier"] = modifiers.get("player_damage_multiplier", 1.0) * 1.15
        modifiers["player_losses_multiplier"] = modifiers.get("player_losses_multiplier", 1.0) * 1.15
        dungeon_tactics["choice"] = "brutal"
    # balanced: no modifiers
    
    battle_payload["modifiers"] = modifiers
    battle_payload["dungeon_tactics"] = dungeon_tactics
    return battle_payload


def _squad_report_block(*, troops: Any, militia_gear: Any,
                        attacker_losses: Any, repo_root: Optional[Path]) -> Dict[str, Any]:
    """D3: squad snapshot + survivors for the battle report.

    Uses the SAME shared combat truth (squad_combat_v1) the battle consumed, so
    the report can never disagree with the resolution. Purely additive."""
    try:
        from game.mvp.squad_combat_v1 import compute_squad_combat_snapshot
        snap = compute_squad_combat_snapshot(
            troops=troops if isinstance(troops, dict) else {},
            militia_gear=militia_gear if isinstance(militia_gear, dict) else {},
            repo_root=repo_root)
    except (OSError, ValueError, TypeError, KeyError, ImportError):
        return {}
    losses = attacker_losses if isinstance(attacker_losses, dict) else {}
    survivors: Dict[str, int] = {}
    for unit_id in sorted((snap.get("unit_counts") or {}).keys()):
        had = int(snap["unit_counts"].get(unit_id, 0) or 0)
        # battle reports unitgear losses under the unitgear/<id> key.
        lost = 0
        for lk, lv in losses.items():
            key = str(lk)
            if key == unit_id or key.endswith("/" + unit_id) or key == f"unitgear/{unit_id}":
                try:
                    lost += int(lv or 0)
                except (ValueError, TypeError) as e:
                    _ = e  # malformed loss value counts as zero (report-only path)
        survivors[unit_id] = max(0, had - lost)
    return {
        "unit_counts": snap.get("unit_counts") or {},
        "base": snap.get("base") or {},
        "gear_delta": snap.get("gear_delta") or {},
        "final": snap.get("final") or {},
        "gear_items": snap.get("gear_items") or [],
        "survivors": survivors,
    }


def validate_raid_squad(
    *,
    villages: Dict[str, Any],
    player_id: str,
    from_village_id: Optional[str],
    troops: Any,
) -> Dict[str, Any]:
    """Pure preflight for DUNGEON_RAID (no side effects).

    Resolves the attacker village and verifies every requested unit count
    against the authoritative village troops. Runs BEFORE key consumption and
    run creation so a rejected command can never burn a dungeon key (D1.2C).
    Reason codes match the existing contract: invalid_from_village /
    no_village / invalid_troops / not_enough_troops.
    """
    attacker_village_id: Optional[str] = None
    if from_village_id:
        v = villages.get(str(from_village_id))
        if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
            attacker_village_id = str(from_village_id)
        else:
            return {"ok": False, "error": "invalid_from_village", "detail": "from_village_id not owned"}
    else:
        for vid, vdata in villages.items():
            if isinstance(vdata, dict) and str(vdata.get("owner_id") or "") == str(player_id):
                attacker_village_id = str(vid)
                break
    if not attacker_village_id:
        return {"ok": False, "error": "no_village", "detail": "Player has no village"}
    vsrc = villages.get(attacker_village_id)
    if not isinstance(vsrc, dict):
        return {"ok": False, "error": "no_village", "detail": "Player village missing"}
    vsrc_troops = vsrc.get("troops") if isinstance(vsrc.get("troops"), dict) else {}

    if not isinstance(troops, dict):
        troops = {}
    normalized: Dict[str, int] = {}
    for uk, uv in sorted(troops.items(), key=lambda kv: str(kv[0])):
        try:
            need = int(uv)
        except (ValueError, TypeError):
            return {"ok": False, "error": "invalid_troops", "detail": {"unit": str(uk)}}
        if need < 0:
            return {"ok": False, "error": "invalid_troops", "detail": {"unit": str(uk)}}
        if need == 0:
            continue
        try:
            have = int(vsrc_troops.get(str(uk), 0) or 0)
        except (ValueError, TypeError):
            have = 0
        if have < need:
            return {"ok": False, "error": "not_enough_troops", "detail": "not enough troops"}
        normalized[str(uk)] = need
    return {"ok": True, "attacker_village_id": attacker_village_id, "troops": normalized}


def apply_dungeon_raid(
    world: Dict[str, Any],
    cmd: Dict[str, Any],
    workdir: str,
) -> Dict[str, Any]:
    """KROK 70: Handle DUNGEON_RAID command.
    
    - Verify dungeon POI
    - Check key gate (tier 3+)
    - Get/create DungeonRun
    - Create enemy squad based on room
    - Call battle engine
    - Save report + replay
    - Advance room or mark CLEARED
    """
    from game.world.map_poi_resolver_v1 import PoiResolverContext

    poi_ctx = PoiResolverContext.from_workdir(workdir)
    payload = cmd.get("payload") or {}
    player_id = str(cmd.get("player_id") or "")
    x = int(payload.get("x") or 0)
    y = int(payload.get("y") or 0)
    troops = payload.get("troops") or {}
    raw_choice = str(payload.get("choice") or "hold").lower()
    # Unify loadout/tactics with PvP ATTACK.
    # Preferred: battle_loadout dict (same schema as ATTACK).
    # Back-compat: payload.tactic / payload.spell_id.
    battle_loadout = payload.get("battle_loadout")
    battle_loadout = battle_loadout if isinstance(battle_loadout, dict) else {}
    tactic = str(payload.get("tactic") or "").strip() or None
    spell_id = str(payload.get("spell_id") or "").strip() or None
    from_village_id = str(payload.get("from_village_id") or "").strip() or None

    # If tactic is not provided explicitly, allow battle_loadout.tactic (unified UX with PvP).
    if (not tactic) and isinstance(battle_loadout, dict):
        bt = str(battle_loadout.get("tactic") or "").strip()
        if bt:
            tactic = bt
    # FIX #5: Initialize key consumption flags
    consumed_key = None
    key_consumed = False
    
    # KROK 100: Single truth for dungeon tactical choice:
    # canonical: breach/hold/gamble
    # legacy mapping:
    # - cautious -> hold
    # - brutal -> breach
    # - balanced -> hold
    # - empty/unknown -> hold
    legacy_map = {
        "cautious": "hold",
        "brutal": "breach",
        "balanced": "hold",
        "": "hold",
        "none": "hold",
        "null": "hold",
    }
    choice = legacy_map.get(raw_choice, raw_choice)
    
    if choice not in ("breach", "hold", "gamble"):
        return {
            "applied": False,
            "error": "invalid_choice",
            "detail": "choice must be breach/hold/gamble"
        }
    
    # Verify dungeon POI
    world_seed = str(world.get("seed") or "1")
    tile = get_tile(x, y, world_seed, poi_context=poi_ctx)
    poi = tile.get("poi") if isinstance(tile, dict) else None
    
    if not poi or str(poi.get("type") or "") != "dungeon":
        return {"applied": False, "error": "not_dungeon", "detail": "Tile is not a dungeon"}
    
    tier = int(poi.get("tier") or 1)
    archetype = str(poi.get("archetype") or "ruins")  # KROK 84: Get archetype from POI
    
    # FIX #1: Validate squad/troops BEFORE gating (so test gets "no_troops" error, not "dungeon_run_disabled")
    # Check troops/squad first
    if not troops or not isinstance(troops, dict):
        troops = {}

    total_troops = 0
    for _tv in troops.values():
        try:
            _ti = int(_tv)
        except (ValueError, TypeError):
            _ti = 1  # malformed value: pass the empty-squad check; the squad validator rejects it cleanly
        if _ti > 0:
            total_troops += _ti
    
    # Also check for militia_gear (legacy support)
    has_militia_gear = False
    try:
        inventory_file = Path(workdir) / "inventory.json"
        if inventory_file.exists():
            inv_doc = _read_json(inventory_file)
            # D2: equipped state is per-player (hero_gear_state_v1). Legacy
            # support: an equipped item referencing militia gear lets the player
            # raid without troops (same intent as village militia_gear).
            from game.gear.hero_gear_state_v1 import equipped_items
            for it in equipped_items(inv_doc if isinstance(inv_doc, dict) else {}, str(player_id)):
                blob = (str(it.get("key") or "") + " " + str(it.get("name") or "")).lower()
                if "militia" in blob:
                    has_militia_gear = True
                    break
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        has_militia_gear = False
    
    if total_troops == 0 and not has_militia_gear:
        return {"applied": False, "error": "no_troops", "detail": "no troops and no militia_gear"}
    
    # KROK 84: Determine repo_root for content registry
    try:
        repo_root = Path(__file__).resolve().parents[2]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        repo_root = None
    # Load world config once (fail-closed only in WORLD profile; legacy behavior preserved by default).
    try:
        from .world_config import load_world_config
        _cfg = load_world_config(workdir)
        _pve_cfg = _cfg.get("pve") if isinstance(_cfg, dict) else {}
        if not isinstance(_pve_cfg, dict):
            _pve_cfg = {}
        _dungeon_cfg = _cfg.get("dungeon") if isinstance(_cfg, dict) else {}
        if not isinstance(_dungeon_cfg, dict):
            _dungeon_cfg = {}
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        _pve_cfg = {}
        _dungeon_cfg = {}
    
    # Check gating: dungeon.run_enabled (default False) - AFTER basic validations
    run_enabled = bool(_dungeon_cfg.get("run_enabled", False))
    if not run_enabled:
        return {
            "applied": False,
            "error": "dungeon_run_disabled",
            "detail": "Dungeon runs are disabled (world_config.dungeon.run_enabled = False)"
        }

    # P10 transplant (2026-07-20): command capacity + tier gating on the LIVE
    # path. Before this, DUNGEON_RAID had NO cap at all — "small elite party"
    # existed only on the alpha path the client bypasses (combat.js re-route).
    # The cap counts the party that actually FIGHTS (troops + gear-derived
    # units, same normalisation the battle uses), and both checks run BEFORE
    # any key is consumed. Capacity is command capacity: base at hero L1,
    # rising with hero level when the hero model is enabled.
    try:
        from game.mvp.dungeon_hero_model_v1 import (
            load_hero_level as _dhm_level,
            squad_capacity as _dhm_capacity,
            tier_locked as _dhm_tier_locked,
        )
        from game.mvp.squad_combat_v1 import (
            load_units_data as _dhm_units,
            normalize_stack as _dhm_norm,
        )
        _hero_lvl = _dhm_level(str(workdir), str(player_id))
        _vdoc0 = _read_json(Path(workdir) / "villages.json")
        _vmap0 = _vdoc0.get("villages") if isinstance(_vdoc0.get("villages"), dict) else {}
        _vsrc0 = next((v for v in _vmap0.values()
                       if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id)), {})
        _mg0 = _vsrc0.get("militia_gear") if isinstance(_vsrc0.get("militia_gear"), dict) else {}
        # Availability outranks capacity: asking for troops you do not own must
        # keep answering not_enough_troops (the downstream validator), not
        # squad_too_large — the cap judges only parties you could really field.
        _own0 = _vsrc0.get("troops") if isinstance(_vsrc0.get("troops"), dict) else {}
        _short0 = any(int(v or 0) > int(_own0.get(str(k), 0) or 0)
                      for k, v in sorted((troops or {}).items(), key=lambda kv: str(kv[0]))
                      if isinstance(v, (int, str)) and str(v).lstrip("-").isdigit() and int(v) > 0)
        _fight0 = {} if _short0 else (_dhm_norm(troops, _mg0, _dhm_units(repo_root)) or {})
        _total0 = sum(max(0, int(v or 0)) for v in _fight0.values())
        _cap0 = _dhm_capacity(_dungeon_cfg, _hero_lvl)
        if _total0 > _cap0:
            return {"applied": False, "error": "squad_too_large",
                    "detail": f"max {_cap0} units (fighting party {_total0})"}
        _equip_probe_milli = 1000
        try:
            from game.gear.hero_gear_combat_v1 import dungeon_damage_summary as _dhm_gear
            if repo_root is not None:
                _equip_probe_milli = int((_dhm_gear(workdir=str(workdir),
                                                    player_id=str(player_id),
                                                    repo_root=repo_root) or {}).get("mult_milli") or 1000)
        except (OSError, ValueError, TypeError, KeyError, ImportError) as e:
            _ = e  # no gear surface -> no equipment; the lock decides on 1000
        if _dhm_tier_locked(_dungeon_cfg, tier=int(tier), hero_level=_hero_lvl,
                            equip_mult_milli=_equip_probe_milli):
            return {"applied": False, "error": "DUNGEON_TIER_LOCKED",
                    "detail": {"tier": int(tier),
                               "requires": "hero_level>=2 OR equipment"}}
    except (OSError, ValueError, TypeError, KeyError, ImportError) as e:
        raise AssertionError("DUNGEON_HERO_MODEL_GATE_FAILED") from e

    
    # D1.2C: resolve the attacker village and validate the requested squad BEFORE
    # any key consumption or run creation — a rejected raid must never burn a key.
    villages_doc = _read_json(Path(workdir) / "villages.json")
    villages = villages_doc.get("villages") or {}
    _val = validate_raid_squad(villages=villages, player_id=player_id,
                               from_village_id=from_village_id, troops=troops)
    if not _val.get("ok"):
        return {"applied": False, "error": str(_val.get("error") or "invalid_troops"),
                "detail": _val.get("detail")}
    attacker_village_id = str(_val.get("attacker_village_id") or "")
    troops = _val.get("troops") or {}
    if not troops:
        # Empty squad is allowed only when the village has militia_gear units
        # (existing contract; checked here so the key below stays untouched).
        _vsrc_live = villages.get(attacker_village_id) if isinstance(villages, dict) else None
        _vsrc_mg = _vsrc_live.get("militia_gear") if isinstance(_vsrc_live, dict) and isinstance(_vsrc_live.get("militia_gear"), dict) else {}
        _mg_sum = 0
        for _k, _v in (_vsrc_mg or {}).items():
            try:
                _vv = int(_v or 0)
            except (ValueError, TypeError):
                _vv = 0
            if _vv > 0:
                _mg_sum += _vv
        if _mg_sum <= 0:
            return {"applied": False, "error": "no_troops", "detail": "no troops and no militia_gear"}

    # KROK 73: Key gate (tier 3+)
    # Legacy gate uses inventory.json unless WORLD item-key gate is enabled (pve.require_dungeon_key).
    use_items_gate = bool(_pve_cfg.get("require_dungeon_key", False))
    if tier >= 3 and (not use_items_gate):
        wd = Path(workdir)
        inventory_file = wd / "inventory.json"
        has_key = False
        items: list = []

        if inventory_file.exists():
            try:
                inv_doc = _read_json(inventory_file)
                items = inv_doc.get("items") or []
                if not isinstance(items, list):
                    return {"applied": False, "error": "inventory_corrupt", "detail": "inventory.items must be a list"}
                for item in items:
                    if isinstance(item, dict):
                        item_key = str(item.get("key") or "")
                        if item_key in ("dungeon_key", f"dungeon_key_tier_{tier}"):
                            qty = int(item.get("qty") or 0)
                            if qty > 0:
                                has_key = True
                                consumed_key = item_key
                                key_consumed = True
                                item["qty"] = qty - 1  # consume exactly one
                                break
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                return {"applied": False, "error": "inventory_read_failed", "detail": "failed to read inventory.json"}

        if not has_key:
            return {"applied": False, "error": "key_required", "detail": f"Dungeon tier {tier} requires a dungeon key"}

        try:
            inv_doc = inv_doc if inventory_file.exists() else {"schema": "inventory_v1", "items": items, "equipped": {}}
            inv_doc["items"] = items
            _write_json(inventory_file, inv_doc)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            return {"applied": False, "error": "key_consume_write_failed", "detail": f"failed to persist key consume: {str(e)}"}
    
    # Get/create dungeon run (this is where the WORLD item-key gate consumes the key,
    # exactly once per run creation — all command validation happened above).
    try:
        run = get_or_create_dungeon_run(workdir, player_id, x, y, world_seed)
    except AssertionError as e:
        if str(e) == "DUNGEON_KEY_MISSING":
            return {"applied": False, "error": "dungeon_key_required",
                    "detail": {"tier": int(tier), "key": f"key/dungeon_t{int(tier)}"}}
        raise
    if not run:
        return {"applied": False, "error": "run_creation_failed"}
    
    current_room = int(run.get("room") or 1)
    if str(run.get("status") or "") == "CLEARED":
        return {"applied": False, "error": "already_cleared", "detail": "Dungeon already cleared"}
    
    if current_room > 3:
        return {"applied": False, "error": "invalid_room", "detail": f"Room {current_room} is beyond room 3"}
    
    # KROK 84: Create enemy squad with archetype
    enemy_squad = create_dungeon_enemy_squad(tier, current_room, archetype, repo_root)
    
    # Create temporary defender village for battle engine
    tick = int(world.get("tick") or 0)
    seed = str(world.get("seed") or "1")
    defender_village_id = f"dungeon_{x}_{y}_room_{current_room}"
    
    # Attacker village + squad were validated by validate_raid_squad() BEFORE the
    # key gates above (D1.2C) — do not re-validate here (single validator, no drift).
    # Re-read villages for the battle snapshot only.
    villages_doc = _read_json(Path(workdir) / "villages.json")
    villages = villages_doc.get("villages") or {}

    # Build battle payload (same semantics as PvP ATTACK)
    battle_payload = {
        "from_village_id": attacker_village_id,
        "to_village_id": defender_village_id,
        "troops": troops,
        "sent_tick": tick,
        "resolve_tick": tick,  # Instant resolve for dungeon
    }

    # Apply tactic/spells via battle_loadout if provided.
    # Back-compat: spell_id becomes hero_spellbook[0] if loadout absent.
    if battle_loadout:
        battle_payload["battle_loadout"] = battle_loadout
    elif spell_id:
        battle_payload["battle_loadout"] = {"hero_spellbook": [spell_id]}

    if (not tactic) and battle_loadout:
        t2 = battle_loadout.get("tactic")
        if isinstance(t2, str) and t2.strip():
            tactic = t2.strip()
    if tactic:
        battle_payload["attacker_tactic"] = tactic
    
    # Apply choice modifiers
    battle_payload = apply_choice_modifiers(choice, battle_payload)
    
    # KROK 116: Dungeon room reward hook - set base loot multiplier by room
    # room 1: small loot (base multiplier 0.8)
    # room 2: medium loot (base multiplier 1.0)
    # room 3: boss loot (base multiplier 1.5) + chance for key/shard
    modifiers = battle_payload.get("modifiers") or {}
    if current_room == 1:
        modifiers["loot_multiplier"] = modifiers.get("loot_multiplier", 1.0) * 0.8
    elif current_room == 2:
        modifiers["loot_multiplier"] = modifiers.get("loot_multiplier", 1.0) * 1.0
    else:  # room 3 (boss)
        modifiers["loot_multiplier"] = modifiers.get("loot_multiplier", 1.0) * 1.5

    # D2: equipped hero gear contributes attacker damage (dungeon raids only).
    # Authoritative: hero_gear_state_v1 equipped items x gear content contract
    # (affixes.damage_boost.value). Integer milli math; with no gear the
    # D2A (2026-07-29, owner Q1 exactly-once mandate): the equipped-hero-
    # damage fold that used to live here is GONE. Damage now reaches battle
    # via `hero.modifiers_milli.damage_mult_milli` → `_hero_combat_modifiers`
    # in battle_v1. Two authorities writing `player_damage_multiplier`
    # (this fold + the ATTACK bridge) had to disappear in the same slice
    # that wired the recompute path — otherwise gear stacked twice on
    # dungeon runs. See hero_gear_battle_bridge_v1 header.
    #
    # The DISPLAY summary (`equipped_damage_summary`) stays wired for the
    # report — it lists which equipped pieces contributed and the pct they
    # aggregate to, so a player can still read WHY damage went up even
    # though the mechanic no longer flows through this compose site. The
    # report reads gear_bonus.items / damage_bonus_pct for its own line.
    try:
        from game.gear.hero_gear_combat_v1 import dungeon_damage_summary as _display_summary
        if repo_root is not None:
            gear_bonus = _display_summary(workdir=str(workdir),
                                          player_id=str(player_id),
                                          repo_root=repo_root)
        else:
            gear_bonus = {"damage_bonus_pct": 0, "mult_milli": 1000, "items": []}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
        gear_bonus = {"damage_bonus_pct": 0, "mult_milli": 1000, "items": []}

    # P10 hero-level damage stays (level-scaled, orthogonal to gear).
    try:
        from game.mvp.dungeon_hero_model_v1 import hero_damage_mult_milli as _dhm_mult
        _hero_mult = int(_dhm_mult(_dungeon_cfg, _hero_lvl))
    except (ImportError, OSError, ValueError, TypeError, KeyError) as e:
        raise AssertionError("DUNGEON_HERO_MULT_FAILED") from e
    if _hero_mult != 1000:
        from game.gear.hero_gear_combat_v1 import compose_mult_milli
        modifiers["player_damage_multiplier"] = compose_mult_milli(
            modifiers.get("player_damage_multiplier", 1000), _hero_mult)
    # Sentinel preserved so any caller downstream still no-ops the (now
    # empty) bridge — exactly-once contract stays intact.
    modifiers["_hero_gear_applied"] = True
    battle_payload["modifiers"] = modifiers

    # Create temporary defender village data
    enemy_gear = create_dungeon_enemy_gear(tier, current_room, archetype)
    temp_villages = {**villages}
    temp_villages[defender_village_id] = {
        "owner_id": f"npc_dungeon_t{tier}_r{current_room}",
        "troops": enemy_squad,
        "militia_gear": enemy_gear,
        "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0},
        "npc_tier": tier,
        "npc_kind": "fortress"  # Dungeons are fortress-type
    }
    
    # Call battle engine
    players_file = Path(workdir) / "players.json"
    players_data = {}
    if players_file.exists():
        try:
            players_doc = _read_json(players_file)
            players_data = players_doc.get("players") or {}
            if not isinstance(players_data, dict):
                return {
                    "applied": False,
                    "error": "players_corrupted",
                    "detail": "players.json is corrupted (players key is not a dict)"
                }
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            return {
                "applied": False,
                "error": "players_parse_failed",
                "detail": f"Cannot parse players.json: {str(e)}"
            }
    else:
        return {
            "applied": False,
            "error": "players_missing",
            "detail": "players.json not found"
        }
    
    state = {
        "world": world,
        "players": players_data,
        "villages": {"villages": temp_villages}
    }
    
    attack_cmd = {
        "id": _new_id("cmd", seed, tick, 200000),
        "player_id": player_id,
        "payload": battle_payload
    }
    
    # Track PvE state machine: submit choice (map breach/hold/gamble to A/B/C for state machine)
    choice_map = {"breach": "A", "hold": "B", "gamble": "C"}
    sm_choice = choice_map.get(choice, "B")
    if "pve_state" in run:
        try:
            from .pve_state_machine import PvEStateMachine
            sm = PvEStateMachine.from_dict(run["pve_state"])
            sm.submit_choice(sm_choice, {"tick": tick, "room": current_room})
            run["pve_state"] = sm.to_dict()
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("DUNGEON_RAID_PVE_STATE_FAILED") from e
    
    battle_result, battle_replay = resolve_battle_v1(state, attack_cmd, {}, workdir=workdir)

    # Apply attacker losses to the real village state (SSOT villages.json).
    # Dungeon raid does NOT pre-deduct troops at send time (instant resolve), so we only subtract losses.
    # This keeps the invariant: you cannot raid without troops/militia_gear, and losses persist.
    try:
        villages_doc_real = _read_json(Path(workdir) / "villages.json")
        vmap_real = villages_doc_real.get("villages") if isinstance(villages_doc_real.get("villages"), dict) else {}
        vsrc_real = vmap_real.get(attacker_village_id) if isinstance(vmap_real, dict) else None
        if not isinstance(vsrc_real, dict):
            raise AssertionError("DUNGEON_RAID_VSRC_MISSING")
        atk_losses = battle_result.get("attacker_losses") if isinstance(battle_result.get("attacker_losses"), dict) else {}
        # subtract classic troops
        troops_real = vsrc_real.get("troops") if isinstance(vsrc_real.get("troops"), dict) else {}
        if not isinstance(troops_real, dict):
            troops_real = {}
        # D3: battle reports losses under unit ids (e.g. spear_t1) for
        # militia_gear kits — map them back to their unitgear id so squad
        # losses actually persist (before this, only a never-produced
        # "unitgear/" key matched and squad units were immortal).
        from game.mvp.squad_combat_v1 import load_units_data as _sq_units
        _units_by_id = _sq_units(repo_root)
        _gear_losses: Dict[str, int] = {}
        for uk, uv in sorted(atk_losses.items(), key=lambda kv: str(kv[0])):
            if not isinstance(uk, str):
                continue
            try:
                lost = int(uv or 0)
            except (ValueError, TypeError):
                lost = 0
            if lost <= 0:
                continue
            if uk.startswith("unitgear/"):
                _gear_losses[uk] = _gear_losses.get(uk, 0) + lost
                continue
            _unit = _units_by_id.get(uk)
            if isinstance(_unit, dict) and str(_unit.get("unitgear_id") or "").startswith("unitgear/"):
                _gid = str(_unit.get("unitgear_id"))
                _gear_losses[_gid] = _gear_losses.get(_gid, 0) + lost
                continue
            if uk not in ("militia", "archer", "scout"):
                continue
            cur = 0
            try:
                cur = int(troops_real.get(uk, 0) or 0)
            except (ValueError, TypeError):
                cur = 0
            troops_real[uk] = max(0, cur - lost)
        vsrc_real["troops"] = troops_real

        # subtract unitgear losses from militia_gear
        mg_real = vsrc_real.get("militia_gear") if isinstance(vsrc_real.get("militia_gear"), dict) else {}
        if not isinstance(mg_real, dict):
            mg_real = {}
        for uk, lost in sorted(_gear_losses.items(), key=lambda kv: str(kv[0])):
            if lost <= 0:
                continue
            cur = 0
            try:
                cur = int(mg_real.get(uk, 0) or 0)
            except (ValueError, TypeError):
                cur = 0
            mg_real[uk] = max(0, cur - lost)
        # canonical key order
        vsrc_real["militia_gear"] = {k: int(mg_real.get(k, 0) or 0) for k in sorted(mg_real.keys())}

        vmap_real[str(attacker_village_id)] = vsrc_real
        villages_doc_real["villages"] = vmap_real
        _write_json(Path(workdir) / "villages.json", villages_doc_real)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        return {"applied": False, "error": "loss_apply_failed", "detail": str(e)}
    
    # Track PvE state machine: resolve outcome
    if "pve_state" in run:
        try:
            from .pve_state_machine import PvEStateMachine
            sm = PvEStateMachine.from_dict(run["pve_state"])
            outcome_type = "SUCCESS" if battle_result.get("winner") == "attacker" else "FAIL"
            sm.resolve({"outcome": outcome_type, "battle_result": battle_result})
            run["pve_state"] = sm.to_dict()
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            raise AssertionError("DUNGEON_RAID_PVE_STATE_FAILED") from e
    
    # A2 (solo-core brief 2026-07-28): a WON dungeon room is CONQUERED — the enemy
    # falls or scatters, never "stands". A MAX_PHASES points-win used to leave the
    # defender squad alive in the report + replay (the owner's hollow-clear finding).
    # Dungeon-scoped on purpose: PvP/raid battles keep the shared engine's semantics.
    # Deterministic: pure function of enemy_squad + the already-resolved battle docs.
    if str(battle_result.get("winner") or "") == "attacker":
        _def_losses = battle_result.get("defender_losses") or {}
        # Phase 2 v4 (2026-07-31): the rout beat must cover BOTH the base
        # troops (militia/archer/scout in `enemy_squad`) AND the units
        # promoted from `enemy_gear` — otherwise a scatter with gear-only
        # residue leaves live cav on the field. Sum expected defender count
        # per unit id from both sources; battle reports its losses under
        # the promoted unit id (e.g. `light_cav_t1`), so the diff works
        # against the flattened dict.
        _expected: Dict[str, int] = {k: int(v or 0) for k, v in enemy_squad.items()}
        try:
            from game.mvp.squad_combat_v1 import (
                normalize_stack as _sq_norm,
                load_units_data as _sq_units,
            )
            _units_by_id = _sq_units(repo_root)
            _promoted = _sq_norm({}, enemy_gear or {}, _units_by_id)
            for k, v in _promoted.items():
                _expected[k] = int(_expected.get(k, 0) or 0) + int(v or 0)
        except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError) as _promote_err:
            # Fall back to enemy_squad-only expectation; the scatter guard will
            # miss gear-promoted residues but battle math itself is unaffected.
            _ = _promote_err
        _def_left = {
            k: max(0, int(_expected.get(k, 0) or 0) - int(_def_losses.get(k, 0) or 0))
            for k in sorted(_expected.keys())
        }
        if any(v > 0 for v in _def_left.values()):
            battle_result["defender_scattered"] = True
            battle_result["defender_losses"] = {
                k: int(_expected.get(k, 0) or 0) for k in sorted(_expected.keys())
            }
            # Replay: terminal rout beat so the viewer ends on an empty field
            # (survivors break and flee), instead of the enemy standing there.
            _phases = battle_replay.get("phases")
            if isinstance(_phases, list) and _phases:
                _snap = dict((_phases[-1] or {}).get("snapshot_after") or {})
                _snap["defender_units"] = {k: 0 for k in sorted(_expected.keys())}
                _snap["defender_morale"] = 0
                if isinstance(_snap.get("defender_units_detail"), dict):
                    _snap["defender_units_detail"] = {
                        k: {**(v if isinstance(v, dict) else {}), "count": 0, "hp": 0}
                        for k, v in sorted(_snap["defender_units_detail"].items())
                    }
                _phases.append({
                    "id": "rout",
                    "events": [{"type": "rout", "side": "defender",
                                "scattered": {k: v for k, v in sorted(_def_left.items()) if v > 0}}],
                    "snapshot_after": _snap,
                })

    # KROK 76: Use battle_id from battle_replay (deterministic from canonical payload)
    # This prevents ID collisions between different players or dungeon raids in the same tick
    battle_id = battle_replay.get("battle_id", "")
    if not battle_id:
        # Fallback (should not happen, but safety check)
        battle_id = _new_id("battle", seed, tick, 300000)
    
    # Save report + replay
    reports_dir = Path(workdir) / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    
    report_id = f"battle_{battle_id}"
    
    report = {
        "schema": "report_v0",
        "id": report_id,
        "event_id": str(battle_id),  # Additive: event_id for listing/filtering
        "kind": "dungeon",  # Additive: kind for filtering
        "tick": tick,
        "attacker_id": player_id,
        "defender_id": f"npc_dungeon_t{tier}_r{current_room}",
        "from_village_id": attacker_village_id,
        "to_village_id": defender_village_id,
        "winner": battle_result.get("winner", ""),
        "attacker_losses": battle_result.get("attacker_losses", {}),
        "defender_losses": battle_result.get("defender_losses", {}),
        # A2: True when the surviving defenders broke and fled on an attacker win
        # (the room is conquered either way — the UI narrates the scatter).
        "defender_scattered": bool(battle_result.get("defender_scattered")),
        "loot": battle_result.get("loot", {}),
        "dungeon_room": current_room,
        "dungeon_tier": tier,
        "choice": choice,
        # B1: the viewer route GET /api/game/replay/<id> serves replays/<id>.json, and the client
        # resolves a battle by "battle_"+event_id — so a dungeon result must (a) persist its replay to
        # replays/battle_<battle_id>.json (below) and (b) advertise that route id, exactly like a raid,
        # so a dungeon WIN and LOSS are replayable, not just a raid.
        "replay_ref": f"battle_{battle_id}.json",
        "replay_id": f"battle_{battle_id}",
        # KROK 124: End-of-run summary data (truth)
        "x": int(x),
        "y": int(y),
        "key_consumed": bool(key_consumed),
        "consumed_key": consumed_key if key_consumed else None,
        "pain_messages": battle_result.get("pain_messages"),
        "lost_villager_names": battle_result.get("lost_villager_names", {}),
        # D2: authoritative gear contribution applied to this battle (empty
        # items + 0 pct when nothing combat-relevant was equipped).
        "gear_bonus": {
            "damage_bonus_pct": int(gear_bonus.get("damage_bonus_pct") or 0),
            "items": list(gear_bonus.get("items") or []),
        },
        # D3: authoritative squad snapshot (same shared truth battle consumed)
        # + per-unit survivors so the report explains gear contribution/losses.
        "squad": _squad_report_block(
            troops=troops,
            militia_gear=(villages.get(attacker_village_id) or {}).get("militia_gear")
            if isinstance(villages.get(attacker_village_id), dict) else {},
            attacker_losses=battle_result.get("attacker_losses", {}),
            repo_root=repo_root,
        ),
    }
    
    # B1: persist the replay where the viewer route can serve it (workdir/replays/battle_<id>.json),
    # mirroring the raid path (tick_runner writes replays/battle_<event_id>.json). It used to land in
    # reports/replay_<id>.json, which /api/game/replay/<id> never reads — so no dungeon replay ever
    # opened (win or loss). Written on both CLEARED and FAILED (this runs before the outcome branch).
    replays_dir = reports_dir.parent / "replays"
    replays_dir.mkdir(parents=True, exist_ok=True)
    replay_file = replays_dir / f"battle_{battle_id}.json"
    _write_json(replay_file, battle_replay)
    
    # KROK 124: Store key_drop and gear_shard in report after rewards calculation (if CLEARED)
    # This will be set below if dungeon is cleared
    report_file = reports_dir / f"{report_id}.json"
    # Don't write yet - wait for rewards if CLEARED
    
    # Advance room or mark CLEARED
    winner = battle_result.get("winner", "")
    if winner == "attacker":
        # P10 transplant: a won room feeds the hero (alpha :776-782 pattern).
        # Deterministic amount, credited once per applied command — the commands
        # ledger dedups by command id, and the duplicate-application test pins it.
        try:
            from game.mvp.dungeon_hero_model_v1 import credit_hero_xp as _dhm_credit,                 xp_for_cleared_room as _dhm_xp
            _xp_gain = _dhm_xp(_dungeon_cfg, tier=int(tier))
            if _xp_gain > 0:
                _dhm_credit(str(workdir), str(player_id), _xp_gain)
        except (ImportError, OSError, ValueError, TypeError, KeyError) as e:
            raise AssertionError("DUNGEON_HERO_XP_FAILED") from e
        next_room = current_room + 1
        if next_room > 3:
            # Fail-closed: validate hero gear drop contract before any CLEARED commit.
            import hashlib
            shard_seed_pre = f"gear_shard_seed_v1|{world_seed}|{x}|{y}|{player_id}|shards"
            shard_hash_pre = hashlib.sha256(shard_seed_pre.encode("utf-8")).hexdigest()
            if repo_root:
                try:
                    gear_config_path = repo_root / "game" / "content" / "gear_v1.json"
                    gear_config_pre = _read_json(gear_config_path) if gear_config_path.exists() else {}
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    return {
                        "applied": False,
                        "error": "gear_drop_contract_invalid",
                        "detail": {"reason": "gear_config_load_failed"},
                    }
                gear_templates_pre = gear_config_pre.get("gear_templates") or []
                try:
                    from game.gear.hero_gear_drop_contract_v1 import (
                        HeroGearDropContractError,
                        resolve_hero_gear_drop,
                    )
                    resolve_hero_gear_drop(
                        repo_root=repo_root,
                        tier=int(tier),
                        roll_hex=str(shard_hash_pre),
                        gear_templates=list(gear_templates_pre) if isinstance(gear_templates_pre, list) else [],
                    )
                except HeroGearDropContractError as e:
                    return {
                        "applied": False,
                        "error": str(e.code),
                        "detail": {"rarity": str(e.rarity), "tier": int(e.tier)},
                    }

            status = "CLEARED"
            next_room = 3
            
            # KROK 85: Dungeon rewards on clear (resources, keys, gear shards)
            rewards = {
                "resources": {},
                "keys": [],
                "gear_shards": []
            }
            
            # MINA C: Invariant reward seed contract (reward_seed_v1)
            try:
                import hashlib
                reward_seed = f"reward_seed_v1|{world_seed}|{x}|{y}|{player_id}|rewards"
                reward_hash = hashlib.sha256(reward_seed.encode("utf-8")).hexdigest()
                reward_roll = int(reward_hash[:8], 16) % 100
                
                # Base resources scale with tier
                base_wood = 50 + (tier * 30)
                base_clay = 40 + (tier * 25)
                base_iron = 30 + (tier * 20)
                base_food = 60 + (tier * 35)
                
                # Roll determines bonus multiplier (0-50% bonus)
                bonus_mult = 1.0 + (reward_roll / 200.0)
                
                rewards["resources"] = {
                    "wood": int(base_wood * bonus_mult),
                    "clay": int(base_clay * bonus_mult),
                    "iron": int(base_iron * bonus_mult),
                    "food": int(base_food * bonus_mult)
                }
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
                try:
                    from game.mvp.activity import append_event
                    append_event(
                        workdir=str(workdir),
                        event_type="dungeon_resource_reward_failed",
                        tick=int(tick),
                        player_id=str(player_id),
                        payload={"x": int(x), "y": int(y), "tier": int(tier), "error": str(e)}
                    )
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                    raise AssertionError("DUNGEON_RAID_EVENT_LOG_FAILED") from e
                return {
                    "applied": False,
                    "error": "resource_reward_failed",
                    "detail": f"Failed to calculate resource reward: {str(e)}"
                }
            
            # KROK 81: Deterministic key drop on dungeon clear (data-driven faucet)
            try:
                import hashlib
                wd = Path(workdir)
                inventory_file = wd / "inventory.json"
                
                # MINA C: Invariant key drop seed contract (key_drop_seed_v1)
                drop_seed = f"key_drop_seed_v1|{world_seed}|{x}|{y}|{player_id}|clear"
                drop_hash = hashlib.sha256(drop_seed.encode("utf-8")).hexdigest()

                # Load faucet definition (SSOT data): game/content/faucets/dungeon_key_drops_v1.json
                repo_root = Path(__file__).resolve().parents[2]
                faucet_path = repo_root / "game" / "content" / "faucets" / "dungeon_key_drops_v1.json"
                if not faucet_path.exists():
                    return {"applied": False, "error": "key_drop_failed", "detail": "missing dungeon_key_drops_v1.json"}
                try:
                    faucet_doc = json.loads(faucet_path.read_text(encoding="utf-8"))
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    return {"applied": False, "error": "key_drop_failed", "detail": f"invalid dungeon_key_drops_v1.json: {str(e)}"}
                drops = faucet_doc.get("drops") if isinstance(faucet_doc, dict) else None
                if not isinstance(drops, dict):
                    return {"applied": False, "error": "key_drop_failed", "detail": "dungeon_key_drops_v1.json missing drops"}

                tier_key = f"tier_{int(tier)}"
                table = drops.get(tier_key)
                if not isinstance(table, list) or not table:
                    return {"applied": False, "error": "key_drop_failed", "detail": f"missing drop table for {tier_key}"}

                # Deterministic weighted selection from hash.
                total_w = 0
                variants = []
                for v in table:
                    if not isinstance(v, dict):
                        continue
                    try:
                        w = int(v.get("weight") or 0)
                    except (ValueError, TypeError):
                        w = 0
                    if w <= 0:
                        continue
                    variants.append({"weight": int(w), "item_id": v.get("item_id")})
                    total_w += int(w)
                if total_w <= 0 or not variants:
                    return {"applied": False, "error": "key_drop_failed", "detail": f"invalid weights for {tier_key}"}
                r = int(drop_hash[:8], 16) % int(total_w)
                acc = 0
                picked = None
                for v in variants:
                    acc += int(v["weight"])
                    if r < acc:
                        picked = v.get("item_id")
                        break

                # Keys are SPENT (items.spend_items via _consume_dungeon_key) and DISPLAYED
                # (status keys_owned) from items.json. So whenever keys are gated on entry
                # (require_dungeon_key) OR the world routes rewards to items, the dropped key
                # MUST mint into items.json too — otherwise it fell to the orphan inventory.json
                # branch below, a store nothing reads, severing the tier ladder and blocking the
                # KEYS_SPENT tutorial step. Legacy inventory.json path only for ungated worlds.
                if picked and (
                    bool(_pve_cfg.get("dungeon_rewards_use_items", False))
                    or bool(_pve_cfg.get("require_dungeon_key", False))
                ):
                    # Mint keys into items.json via registry-guarded minting (SSOT key store).
                    try:
                        from .minting import mint_items
                        item_id = str(picked)
                        mint_items(
                            workdir=workdir,
                            player_id=str(player_id),
                            items={item_id: 1},
                            source="dungeon",
                            source_ref=f"dungeon_{x}_{y}_tier{tier}_room{current_room}",
                            tick=int(tick),
                        )
                        rewards.setdefault("keys", []).append(item_id)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                        return {"applied": False, "error": "key_drop_failed", "detail": f"Failed to mint key drop: {str(e)}"}

                elif picked:
                    # Legacy profile: persist dungeon keys into inventory.json
                    # MINA A: Fail-closed key drop
                    try:
                        if inventory_file.exists():
                            inv_doc = _read_json(inventory_file)
                        else:
                            inv_doc = {"schema": "inventory_v1", "items": []}
                        
                        items = inv_doc.get("items") or []
                        if not isinstance(items, list):
                            items = []
                        
                        key_to_drop = str(picked)
                        has_key = False
                        for item in items:
                            if isinstance(item, dict) and str(item.get("key") or "") == key_to_drop:
                                item["qty"] = int(item.get("qty") or 0) + 1
                                has_key = True
                                break
                        
                        if not has_key:
                            item_id = hashlib.sha256(f"{drop_seed}_key".encode("utf-8")).hexdigest()[:16]
                            items.append({
                                "item_id": item_id,
                                "type": "key",
                                "key": key_to_drop,
                                "qty": 1,
                                "source": {"kind": "dungeon_clear", "x": x, "y": y, "tier": tier}
                            })
                        
                        inv_doc["items"] = items
                        _write_json(inventory_file, inv_doc)
                        rewards.setdefault("keys", []).append(key_to_drop)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        # MINA A: Log and return error
                        try:
                            from game.mvp.activity import append_event
                            append_event(
                                workdir=str(workdir),
                                event_type="dungeon_key_drop_failed",
                                tick=int(tick),
                                player_id=str(player_id),
                                payload={
                                    "x": int(x),
                                    "y": int(y),
                                    "tier": int(tier),
                                    "key_to_drop": str(key_to_drop),
                                    "error": str(e)
                                }
                            )
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                            raise AssertionError("DUNGEON_RAID_REWARD_MINT_FAILED") from e
                        return {
                            "applied": False,
                            "error": "key_drop_failed",
                            "detail": f"Failed to save key drop: {str(e)}"
                        }
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                # MINA A: Seed calculation failed
                try:
                    from game.mvp.activity import append_event
                    append_event(
                        workdir=str(workdir),
                        event_type="dungeon_key_drop_calc_failed",
                        tick=int(tick),
                        player_id=str(player_id),
                        payload={"x": int(x), "y": int(y), "tier": int(tier), "error": str(e)}
                    )
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                    raise AssertionError("DUNGEON_RAID_EVENT_LOG_FAILED") from e
                return {
                    "applied": False,
                    "error": "key_drop_calc_failed",
                    "detail": f"Failed to calculate key drop: {str(e)}"
                }
            
            # KROK 85: Gear shards reward (deterministic, tier-based)
            try:
                # MINA C: Invariant gear shard seed contract (gear_shard_seed_v1)
                import hashlib
                shard_seed = f"gear_shard_seed_v1|{world_seed}|{x}|{y}|{player_id}|shards"
                shard_hash = hashlib.sha256(shard_seed.encode("utf-8")).hexdigest()
                shard_roll = int(shard_hash[:8], 16) % 100
                
                # KROK 89: Gear drops with rarity, slot, and affix
                # Load gear config for templates
                gear_config = {}
                if repo_root:
                    try:
                        gear_config_path = repo_root / "game" / "content" / "gear_v1.json"
                        if gear_config_path.exists():
                            gear_config = _read_json(gear_config_path)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        raise AssertionError("DUNGEON_RAID_GEAR_CONFIG_LOAD_FAILED") from e
                
                gear_templates = gear_config.get("gear_templates") or []
                rarities = gear_config.get("rarities") or {}
                
                # Hero gear drop is loot-table driven (deterministic). Fail-closed before CLEARED.
                try:
                    from game.gear.hero_gear_drop_contract_v1 import (
                        HeroGearDropContractError,
                        resolve_hero_gear_drop,
                    )
                    shard_hex = str(shard_hash)
                    picked = resolve_hero_gear_drop(
                        repo_root=repo_root,
                        tier=int(tier),
                        roll_hex=shard_hex,
                        gear_templates=list(gear_templates) if isinstance(gear_templates, list) else [],
                    )
                    if isinstance(picked, dict) and str(picked.get("id") or ""):
                        rewards["gear_shards"].append({
                            "type": "gear",
                            "gear_id": picked.get("id"),
                            "slot": picked.get("slot"),
                            "rarity": picked.get("rarity"),
                            "name": picked.get("name"),
                            "affix": picked.get("affix"),
                        })
                except HeroGearDropContractError as e:
                    return {
                        "applied": False,
                        "error": str(e.code),
                        "detail": {"rarity": str(e.rarity), "tier": int(e.tier)},
                    }
                except (AssertionError, ValueError, TypeError) as e:
                    return {
                        "applied": False,
                        "error": "gear_drop_contract_invalid",
                        "detail": {"reason": str(e)},
                    }
                if rewards["gear_shards"]:
                    try:
                        wd = Path(workdir)
                        inventory_file = wd / "inventory.json"
                        if inventory_file.exists():
                            inv_doc = _read_json(inventory_file)
                        else:
                            inv_doc = {"schema": "inventory_v1", "items": []}
                        
                        items = inv_doc.get("items") or []
                        if not isinstance(items, list):
                            items = []
                        
                        for gear_item in rewards["gear_shards"]:
                            if gear_item.get("type") == "gear":
                                gear_id = gear_item.get("gear_id")
                                gear_slot = gear_item.get("slot")
                                gear_rarity = gear_item.get("rarity")
                                gear_name = gear_item.get("name")
                                gear_affix = gear_item.get("affix")
                                
                                gear_item_id = hashlib.sha256(f"{shard_seed}_{gear_id}".encode("utf-8")).hexdigest()[:16]

                                # Contract-driven deterministic RNG stats for HERO gear drops.
                                from aurion_core.canonical_json import canonical_dumps
                                from game.gear.hero_stats_roll_v1 import load_hero_rng_stats_contract, roll_stats

                                stats_contract = load_hero_rng_stats_contract(repo_root=Path(__file__).resolve().parents[2])
                                stats_seed_material = {
                                    "kind": "hero_rng_stats_dungeon_drop",
                                    "seed": str(shard_seed),
                                    "player_id": str(player_id),
                                    "item_id": str(gear_item_id),
                                    "gear_id": str(gear_id),
                                    "rarity": str(gear_rarity),
                                    "slot": str(gear_slot),
                                    "x": int(x),
                                    "y": int(y),
                                    "tier": int(tier),
                                }
                                stats_seed_hex = hashlib.sha256(canonical_dumps(stats_seed_material).encode("utf-8")).hexdigest()
                                stats_seed_int = int(stats_seed_hex[:16], 16)
                                rng_stats = roll_stats(seed_int=stats_seed_int, rarity=str(gear_rarity), slot=str(gear_slot), contract=stats_contract)
                                rng_stats_hash = hashlib.sha256(canonical_dumps(rng_stats).encode("utf-8")).hexdigest()

                                items.append({
                                    "item_id": str(gear_item_id),
                                    "type": "equipment",
                                    "key": str(gear_id),
                                    "slot": str(gear_slot),
                                    "rarity": str(gear_rarity),
                                    "name": str(gear_name),
                                    "affix": str(gear_affix),
                                    "rng_stats": dict(rng_stats),
                                    "rng_stats_hash": str(rng_stats_hash),
                                    "qty": 1,
                                    "owner_id": str(player_id),
                                    "source": {"kind": "dungeon_clear", "x": int(x), "y": int(y), "tier": int(tier), "rng_stats_hash": str(rng_stats_hash)},
                                })
                            else:
                                shard_type = gear_item.get("type")
                                shard_qty = int(gear_item.get("qty") or 1)
                                found = False
                                for item in items:
                                    if isinstance(item, dict) and str(item.get("key") or "") == shard_type:
                                        item["qty"] = int(item.get("qty") or 0) + shard_qty
                                        found = True
                                        break
                                if not found:
                                    shard_id = hashlib.sha256(f"{shard_seed}_{shard_type}".encode("utf-8")).hexdigest()[:16]
                                    items.append({
                                        "item_id": shard_id,
                                        "type": "shard",
                                        "key": shard_type,
                                        "qty": shard_qty,
                                        "source": {"kind": "dungeon_clear", "x": x, "y": y, "tier": tier}
                                    })
                        
                        inv_doc["items"] = items
                        _write_json(inventory_file, inv_doc)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        try:
                            from game.mvp.activity import append_event
                            append_event(
                                workdir=str(workdir),
                                event_type="dungeon_gear_drop_failed",
                                tick=int(tick),
                                player_id=str(player_id),
                                payload={"x": int(x), "y": int(y), "tier": int(tier), "error": str(e)}
                            )
                        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                            raise AssertionError("DUNGEON_RAID_REWARD_MINT_FAILED") from e
                        return {
                            "applied": False,
                            "error": "gear_drop_failed",
                            "detail": f"Failed to save gear drop: {str(e)}"
                        }
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                try:
                    from game.mvp.activity import append_event
                    append_event(
                        workdir=str(workdir),
                        event_type="dungeon_gear_shard_calc_failed",
                        tick=int(tick),
                        player_id=str(player_id),
                        payload={"x": int(x), "y": int(y), "tier": int(tier), "error": str(e)}
                    )
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                    raise AssertionError("DUNGEON_RAID_EVENT_LOG_FAILED") from e
                return {
                    "applied": False,
                    "error": "gear_shard_calc_failed",
                    "detail": f"Failed to calculate gear shard: {str(e)}"
                }
        else:
            status = "ACTIVE"
            rewards = None  # No rewards if not cleared
        
        # Update run in SSOT with completion fields
        update_dungeon_run(
            workdir, 
            run, 
            choice, 
            next_room, 
            status,
            tick=int(tick),
            event_id=str(battle_id),
            winner=str(winner),
            rewards=rewards if status == "CLEARED" else None,
            gear_bonus=gear_bonus,
            squad=report.get("squad")
        )
        
        # KROK 2: Bump world stats counters (SSOT)
        try:
            from game.mvp.metrics import bump_stats_int, bump_stats_map, update_world_stats
            wpath = Path(workdir) / "world.json"
            wdoc = _read_json(wpath, {"schema": "world_v0", "tick": int(tick), "stats": {}})
            stats = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
            if not isinstance(stats, dict):
                stats = {}
            
            # Bump total runs
            bump_stats_int(stats, "dungeon_runs_total", 1)
            bump_stats_map(stats, "dungeon_runs_by_tier", str(tier), 1)
            
            # Bump win/loss counters
            if status == "CLEARED":
                bump_stats_int(stats, "dungeon_runs_won_total", 1)
                bump_stats_map(stats, "dungeon_wins_by_tier", str(tier), 1)
            elif status == "FAILED":
                bump_stats_int(stats, "dungeon_runs_lost_total", 1)
            
            # Update world.json
            update_world_stats(str(workdir), tick=int(tick), updates=stats)
        except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            # Best-effort: stats update failure should not break dungeon run
            _ = e  # Explicitly acknowledge exception
        
        # KROK 129: Increment weekly stats for dungeon clear
        if status == "CLEARED":
            try:
                from game.mvp.weekly_stats import increment_dungeon_clear
                increment_dungeon_clear(str(workdir), str(player_id), int(tick))
            except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                # Fail silently - weekly stats are optional
                # Log to ops for forensics
                try:
                    from game.mvp.activity import append_event
                    append_event(
                        workdir=str(workdir),
                        event_type="weekly_stats_increment_failed",
                        tick=int(tick),
                        player_id=str(player_id),
                        payload={"error": str(e)}
                    )
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
                    raise AssertionError("DUNGEON_RAID_EVENT_LOG_FAILED") from e
        
        # KROK 124: Store key_drop and gear_shard in report after rewards calculation
        # KROK 132: Calculate net gain (loot - lost value estimate)
        if status == "CLEARED" and rewards:
            report["key_drop"] = rewards.get("keys", [None])[0] if rewards.get("keys") else None
            report["gear_shard"] = rewards.get("gear_shards", [None])[0] if rewards.get("gear_shards") else None
            
            # KROK 132: Net gain estimate (loot - lost unit value)
            loot_resources = rewards.get("resources", {})
            loot_total = sum(int(loot_resources.get(rk, 0)) for rk in ("wood", "clay", "iron", "food"))
            
            # Simple estimate: 10 resources per unit lost (can be refined later)
            attacker_losses = battle_result.get("attacker_losses", {})
            total_lost_units = sum(int(count) for count in attacker_losses.values())
            lost_value_estimate = total_lost_units * 10
            
            net_gain = loot_total - lost_value_estimate
            report["net_gain"] = {
                "resources": net_gain,
                "loot_total": loot_total,
                "lost_value_estimate": lost_value_estimate,
                "note": "estimate"
            }
        
        # Write report (now includes all summary data)
        _write_json(report_file, report)
        
        # MINA A: Fail-closed resource rewards
        if status == "CLEARED" and rewards and rewards.get("resources"):
            try:
                villages_doc = _read_json(Path(workdir) / "villages.json")
                villages = villages_doc.get("villages") or {}
                village_found = False
                for vid, vdata in villages.items():
                    if isinstance(vdata, dict) and str(vdata.get("owner_id") or "") == str(player_id):
                        v_resources = vdata.get("resources") or {}
                        for res_type, res_amount in rewards["resources"].items():
                            current = int(v_resources.get(res_type, 0) or 0)
                            v_resources[res_type] = current + int(res_amount)
                        vdata["resources"] = v_resources
                        villages_doc["villages"] = villages
                        _write_json(Path(workdir) / "villages.json", villages_doc)
                        village_found = True
                        break
                if not village_found:
                    return {
                        "applied": False,
                        "error": "village_not_found",
                        "detail": "Player village not found for resource reward"
                    }
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                # MINA A: Log failure and return error
                try:
                    from game.mvp.activity import append_event
                    append_event(
                        workdir=str(workdir),
                        event_type="dungeon_resource_apply_failed",
                        tick=int(tick),
                        player_id=str(player_id),
                        payload={
                            "x": int(x),
                            "y": int(y),
                            "tier": int(tier),
                            "error": str(e)
                        }
                    )
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                    raise AssertionError("DUNGEON_RAID_EVENT_LOG_FAILED") from e
                return {
                    "applied": False,
                    "error": "resource_apply_failed",
                    "detail": f"Failed to apply resource reward: {str(e)}"
                }
        
        result = {
            "applied": True,
            "room": current_room,
            "next_room": next_room if next_room <= 3 else None,
            "status": status,
            "report_id": report_id,
            "replay_ref": f"battle_{battle_id}.json",
            "battle_result": battle_result,
            "rewards": rewards if status == "CLEARED" else None,  # KROK 85: Include rewards in response
            "key_consumed": bool(key_consumed),  # FIX #5: Signal key consumption to UI
            "consumed_key": consumed_key if key_consumed else None,
            "gear_bonus": {
                "damage_bonus_pct": int(gear_bonus.get("damage_bonus_pct") or 0),
                "items": list(gear_bonus.get("items") or []),
            },
        }
        return result
    else:
        # Player lost - mark as FAILED
        update_dungeon_run(
            workdir, 
            run, 
            choice, 
            current_room, 
            "FAILED",
            tick=int(tick),
            event_id=str(battle_id),
            winner=str(winner),
            gear_bonus=gear_bonus,
            squad=report.get("squad")
        )
        
        # KROK 2: Bump world stats counters (SSOT)
        try:
            from game.mvp.metrics import bump_stats_int, bump_stats_map, update_world_stats
            wpath = Path(workdir) / "world.json"
            wdoc = _read_json(wpath, {"schema": "world_v0", "tick": int(tick), "stats": {}})
            stats = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
            if not isinstance(stats, dict):
                stats = {}
            
            # Bump total runs
            bump_stats_int(stats, "dungeon_runs_total", 1)
            bump_stats_map(stats, "dungeon_runs_by_tier", str(tier), 1)
            # Bump loss counter
            bump_stats_int(stats, "dungeon_runs_lost_total", 1)
            
            # Update world.json
            update_world_stats(str(workdir), tick=int(tick), updates=stats)
        except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            # Best-effort: stats update failure should not break dungeon run
            _ = e  # Explicitly acknowledge exception
        
        # D2: the FAILED branch previously never wrote the battle report even
        # though DUNGEON_ROOM_COMPLETED references report_id — the player could
        # not see why the raid was lost (or what their gear contributed).
        _write_json(report_file, report)

        result = {
            "applied": True,
            "room": current_room,
            "status": "FAILED",
            "report_id": report_id,
            "replay_ref": f"battle_{battle_id}.json",
            "battle_result": battle_result,
            "key_consumed": bool(key_consumed),  # KROK 101: Signal key consumption even on failure
            "consumed_key": consumed_key if key_consumed else None,
            "gear_bonus": {
                "damage_bonus_pct": int(gear_bonus.get("damage_bonus_pct") or 0),
                "items": list(gear_bonus.get("items") or []),
            },
        }
        return result
