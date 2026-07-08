"""Squad gear UI projection v1 (D3) — server-derived, read-only, player-scoped.

Everything the Army "Squad workshop" renders comes from here so the client
never derives economic or combat truth:

- villagers: pool truth (villager_pools) + base troops,
- available_gear: the player's OWN unequipped unitgear kits (items.json
  fungible) with unit identity + per-kit attack/defense from the SHARED combat
  truth (squad_combat_v1 — the same numbers battle uses),
- loadout/preview: the village's equipped squad (militia_gear) snapshot;
  optional what-if for a selected kit+quantity computed server-side,
- actions: which commands the panel may send, with server-explained
  availability.

The projection never mutates any store and never exposes another player's
inventory, villages or squads. Loadout mapping decision (D3_DISCOVERY.md #6):
one unitgear KIT is the villager's full weapon+armor loadout; loadout.weapon /
loadout.armor expose the kit's attack and defense aspects — no dual-slot
mechanic exists or is invented.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from game.mvp.squad_combat_v1 import (
    compute_squad_combat_snapshot,
    load_units_data,
    unit_battle_stats,
)

SCHEMA = "squad_gear_projection_v1"


def _read_json(path: Path, default: Any) -> Any:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if obj is not None else default
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return default


def _player_village(wd: Path, player_id: str, village_id: str = "") -> Optional[Dict[str, Any]]:
    vmap = _read_json(wd / "villages.json", {}).get("villages") or {}
    if village_id:
        v = vmap.get(str(village_id))
        if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
            return {"id": str(village_id), **v}
        return None
    for vid in sorted(vmap.keys(), key=str):
        v = vmap.get(vid)
        if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
            return {"id": str(vid), **v}
    return None


def _unit_for_gear(units_data: Dict[str, Any], unitgear_id: str) -> Optional[Dict[str, Any]]:
    for unit_id, unit_data in sorted((units_data or {}).items()):
        if isinstance(unit_data, dict) and str(unit_data.get("unitgear_id", "")) == str(unitgear_id):
            return {"unit_id": str(unit_id), **unit_data}
    return None


def squad_gear_projection(*, workdir: str, player_id: str,
                          village_id: str = "",
                          selected_gear: str = "",
                          selected_quantity: int = 0,
                          repo_root: Optional[Path] = None) -> Dict[str, Any]:
    wd = Path(workdir)
    pid = str(player_id)
    units_data = load_units_data(repo_root)
    stats = unit_battle_stats(units_data)

    village = _player_village(wd, pid, village_id)
    vid = str(village.get("id")) if village else ""
    troops = (village.get("troops") if village else {}) or {}
    militia_gear = (village.get("militia_gear") if village else {}) or {}
    if not isinstance(militia_gear, dict):
        militia_gear = {}

    # Villagers: alive/wounded pool truth + base troop bodies.
    pools = _read_json(wd / "villager_pools.json", {}).get("pools") or {}
    pool = pools.get(vid) if isinstance(pools, dict) else None
    base_bodies = sum(int(troops.get(u, 0) or 0) for u in ("militia", "archer", "scout"))
    villagers = {
        "alive": int((pool or {}).get("alive") or base_bodies),
        "wounded": int((pool or {}).get("wounded") or 0),
        "base_units": {u: int(troops.get(u, 0) or 0) for u in ("militia", "archer", "scout")
                       if int(troops.get(u, 0) or 0) > 0},
    }

    # Available gear: the player's OWN unequipped kits only.
    items_players = _read_json(wd / "items.json", {}).get("players") or {}
    fungible = ((items_players.get(pid) or {}).get("fungible") or {}) if isinstance(items_players, dict) else {}
    available_gear: List[Dict[str, Any]] = []
    for gid in sorted(fungible.keys(), key=str):
        if not str(gid).startswith("unitgear/"):
            continue
        qty = int(fungible.get(gid) or 0)
        if qty <= 0:
            continue
        unit = _unit_for_gear(units_data, str(gid))
        if not unit:
            continue
        s = stats.get(unit["unit_id"]) or {}
        available_gear.append({
            "item_id": str(gid),
            "unit_type": unit["unit_id"],
            "role": str(unit.get("role") or ""),
            "tier": int(unit.get("tier") or 1),
            "quantity": qty,
            "attack_per_unit": int(s.get("atk", 0) or 0),
            "defense_per_unit": int(s.get("def", 0) or 0),
        })

    # Craftable unit-gear recipes: a READ-ONLY surface of the SSOT so the player
    # can craft (not just equip). Craft itself stays instant in the handler —
    # this is display only (no queue, no mechanic).
    craftable: List[Dict[str, Any]] = []
    try:
        recipes_doc = _read_json(Path(repo_root) / "game" / "content" / "crafting" / "unitgear_recipes_v1.json", {}) if repo_root else {}
        recipes = recipes_doc.get("recipes") if isinstance(recipes_doc.get("recipes"), dict) else {}
        unlocked = set((items_players.get(pid) or {}).get("unlocked_blueprints") or []) if isinstance(items_players, dict) else set()
        vres = (village.get("resources") if village else {}) or {}
        wlv = int(((village.get("buildings") if village else {}) or {}).get("workshop", 0) or 0)
        for bp_id in sorted(recipes.keys()):
            r = recipes[bp_id]
            if not isinstance(r, dict):
                continue
            inputs = r.get("inputs") if isinstance(r.get("inputs"), dict) else {}
            out = r.get("output") if isinstance(r.get("output"), dict) else {}
            oid = str(out.get("item_id") or "")
            if not oid.startswith("unitgear/"):
                continue
            unit = _unit_for_gear(units_data, oid) or {}
            has_bp = (str(bp_id) in unlocked) or int(fungible.get(bp_id, 0) or 0) >= 1
            affordable = all(int(vres.get(k, 0) or 0) >= int(iv or 0) for k, iv in inputs.items())
            craftable.append({
                "blueprint_id": str(bp_id),
                "output_item_id": oid,
                "unit_type": str(unit.get("unit_id") or ""),
                "role": str(unit.get("role") or ""),
                "tier": int(unit.get("tier") or 1),
                "inputs": {str(k): int(v or 0) for k, v in inputs.items()},
                "unlocked": bool(has_bp),
                "affordable": bool(affordable),
                "workshop_ok": wlv >= 1,
            })
    except (OSError, ValueError, TypeError, KeyError):
        craftable = []

    # Current equipped squad snapshot (shared truth — what battle will use).
    snapshot = compute_squad_combat_snapshot(
        troops=troops, militia_gear=militia_gear,
        units_data=units_data, repo_root=repo_root)

    # Loadout: server-validated what-if for a selected kit (quantity capped by
    # owned stock); defaults to the currently equipped squad when nothing is
    # selected. weapon/armor expose the SAME kit's attack/defense aspects.
    sel_gear = str(selected_gear or "")
    sel_qty = 0
    sel_unit = None
    if sel_gear:
        owned = next((g for g in available_gear if g["item_id"] == sel_gear), None)
        if owned is not None:
            try:
                sel_qty = max(0, min(int(selected_quantity or 0), int(owned["quantity"])))
            except (ValueError, TypeError):
                sel_qty = 0
            if sel_qty > 0:
                sel_unit = _unit_for_gear(units_data, sel_gear)
    if sel_unit is not None and sel_qty > 0:
        what_if_gear = dict(militia_gear)
        what_if_gear[sel_gear] = int(what_if_gear.get(sel_gear, 0) or 0) + sel_qty
        preview_snapshot = compute_squad_combat_snapshot(
            troops=troops, militia_gear=what_if_gear,
            units_data=units_data, repo_root=repo_root)
        s = stats.get(sel_unit["unit_id"]) or {}
        loadout = {
            "weapon": {"item_id": sel_gear, "attack_delta": sel_qty * int(s.get("atk", 0) or 0)},
            "armor": {"item_id": sel_gear, "defense_delta": sel_qty * int(s.get("def", 0) or 0)},
            "role": str(sel_unit.get("role") or ""),
            "unit_type": sel_unit["unit_id"],
            "quantity": int(sel_qty),
        }
    else:
        preview_snapshot = snapshot
        loadout = {"weapon": None, "armor": None, "role": "", "unit_type": "", "quantity": 0}

    actions: List[Dict[str, Any]] = []
    if village:
        can_equip = bool(available_gear)
        actions.append({
            "id": "equip_villagers",
            "command": "EQUIP_VILLAGERS",
            "enabled": can_equip,
            "reason_key": "" if can_equip else "squad.noGear",
        })
        ready = bool(snapshot["unit_counts"])
        actions.append({
            "id": "goto_battle",
            "command": "DUNGEON_RAID",
            "enabled": ready,
            "reason_key": "" if ready else "squad.noSquad",
        })

    return {
        "schema": SCHEMA,
        "player_id": pid,
        "village_id": vid,
        "villagers": [villagers],
        "available_gear": available_gear,
        "craftable": craftable,
        "loadout": loadout,
        "preview": {
            "attack": int(preview_snapshot["final"]["attack"]),
            "defense": int(preview_snapshot["final"]["defense"]),
            "power": int(preview_snapshot["final"]["attack"] + preview_snapshot["final"]["defense"]),
            "gear_delta": {
                "attack": int(preview_snapshot["gear_delta"]["attack"]),
                "defense": int(preview_snapshot["gear_delta"]["defense"]),
            },
            "source": "server",
        },
        "squad": {
            "unit_counts": snapshot["unit_counts"],
            "gear_items": snapshot["gear_items"],
            "base": snapshot["base"],
            "final": snapshot["final"],
        },
        "actions": actions,
    }
