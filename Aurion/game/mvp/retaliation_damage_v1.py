"""Building damage + resource siphon on lost NPC retaliation.
The fat-tail stake that makes ignoring an incoming attack cost
something you actually feel — and REPEATED ignores hurt MORE.

Design (Phase 1 STAKES + owner strengthen 2026-07-30):
- V1 draft (one strike, 1 building, no siphon) was structurally
  correct but too soft: owner: "delta, not tension. And soft stakes
  make Phase 2's decision moot."
- V2 (this): tracks per-player strike history. Nth ignored strike
  applies band N's damage (config bands).
    1st  = 1 building level  (tutorial mercy)
    2nd  = 2 building levels + 5% resource siphon
    3rd+ = 3 building levels + 12% resource siphon
- Rationale: keep the first strike survivable so a fresh player
  can absorb it and LEARN. From strike 2, the raiders are angry
  and each fresh ignore compounds.

Semantics:
- Fires ONLY on `attacker_id == "npc_raiders"` AND `winner == "attacker"`.
- Idempotent by event_id. Retry-safe.
- Deterministic: building pick = config priority list order.
- Strike count = length of applied_events list per player. Persisted
  in world["retaliation_damage"]["strike_count_by_player"] for fast
  reads; applied_events remains the authority.
- Building floors respected (hq never touched, crop_field floors at 1).
- Resource siphon = <band_bp>/10000 fraction of the defender village's
  current resources, applied per resource key. Fail-soft.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


CONFIG_PATH = ("game", "content", "threat", "retaliation_damage_v1.json")
STATE_KEY = "retaliation_damage"
APPLIED_EVENTS_KEY = "applied_events"
STRIKE_COUNT_KEY = "strike_count_by_player"


def _load_config(repo_root: Path) -> Dict[str, Any]:
    p = Path(repo_root)
    for seg in CONFIG_PATH:
        p = p / seg
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as _e:
        print("[OPS_WARN] retaliation_damage_v1 config unreadable:", str(_e))
        return {"enabled": False, "damage": {}, "trigger": {}, "escalation": {}}
    if not isinstance(obj, dict):
        return {"enabled": False, "damage": {}, "trigger": {}, "escalation": {}}
    return obj


def _state(world: Dict[str, Any]) -> Dict[str, Any]:
    rd = world.get(STATE_KEY)
    if not isinstance(rd, dict):
        rd = {}
        world[STATE_KEY] = rd
    rd.setdefault("schema", "retaliation_damage_v1")
    if not isinstance(rd.get(APPLIED_EVENTS_KEY), list):
        rd[APPLIED_EVENTS_KEY] = []
    if not isinstance(rd.get(STRIKE_COUNT_KEY), dict):
        rd[STRIKE_COUNT_KEY] = {}
    return rd


def _trigger_matches(cfg: Dict[str, Any], *, attacker_id: str, winner: str,
                     def_loss_ratio_milli: int) -> bool:
    trig = cfg.get("trigger") if isinstance(cfg.get("trigger"), dict) else {}
    want_attacker = str(trig.get("attacker_id") or "")
    if want_attacker and str(attacker_id) != want_attacker:
        return False
    want_winner = str(trig.get("winner") or "")
    if want_winner and str(winner) != want_winner:
        return False
    min_ratio = int(trig.get("min_defender_loss_ratio_milli") or 0)
    if def_loss_ratio_milli < min_ratio:
        return False
    return True


def _defender_loss_ratio_milli(def_start_total: int, def_after_total: int) -> int:
    if def_start_total <= 0:
        return 1000
    lost = max(0, int(def_start_total) - int(def_after_total))
    return int(round(1000 * lost / max(1, int(def_start_total))))


def _pick_band(cfg: Dict[str, Any], strike_count: int) -> Optional[Dict[str, Any]]:
    esc = cfg.get("escalation") if isinstance(cfg.get("escalation"), dict) else {}
    bands = esc.get("bands") if isinstance(esc.get("bands"), list) else []
    for b in bands:
        if not isinstance(b, dict):
            continue
        lo = int(b.get("strike_from") or 1)
        hi = int(b.get("strike_to") or lo)
        if lo <= int(strike_count) <= hi:
            return b
    return None


def _pick_damage_building(cfg: Dict[str, Any], *, buildings: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    dmg = cfg.get("damage") if isinstance(cfg.get("damage"), dict) else {}
    never = set(str(x) for x in (dmg.get("never_damage") or []))
    priority: List[Dict[str, Any]] = dmg.get("priority") or []
    if not isinstance(priority, list):
        return None
    for entry in priority:
        if not isinstance(entry, dict):
            continue
        bkey = str(entry.get("building") or "")
        if not bkey or bkey in never:
            continue
        cur_lv = int((buildings or {}).get(bkey) or 0)
        floor = int(entry.get("floor") or 0)
        if cur_lv > floor:
            return entry
    return None


# Kept as a public alias so any external caller keeps compiling.
pick_damage_building = _pick_damage_building


def _apply_resource_siphon(resources: Dict[str, Any], siphon_bp: int) -> Dict[str, int]:
    """Take a bp/10000 fraction of each stored resource. Returns the
    absolute amounts drained per key (for the report)."""
    drained: Dict[str, int] = {}
    if siphon_bp <= 0 or not isinstance(resources, dict):
        return drained
    for k in ("wood", "clay", "iron", "food"):
        try:
            cur = int(resources.get(k) or 0)
        except (TypeError, ValueError):
            cur = 0
        if cur <= 0:
            continue
        take = int(cur) * int(siphon_bp) // 10000
        if take <= 0:
            continue
        resources[k] = max(0, cur - take)
        drained[k] = int(take)
    return drained


def apply_retaliation_damage(
    *,
    world: Dict[str, Any],
    villages: Dict[str, Any],
    event: Dict[str, Any],
    battle_result: Dict[str, Any],
    repo_root: Path,
) -> Optional[Dict[str, Any]]:
    """Apply escalating building damage + resource siphon to the
    defender AFTER _resolve_battle when the trigger matches.

    Idempotent by event.id. Escalates by absorbed-strike count per
    defender player.
    """
    ev_id = str(event.get("id") or "")
    if not ev_id:
        return None
    st = _state(world)
    if ev_id in st.get(APPLIED_EVENTS_KEY, []):
        return None

    cfg = _load_config(repo_root)
    if not bool(cfg.get("enabled", False)):
        return None

    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    attacker_id = str(battle_result.get("attacker_id") or payload.get("attacker_id") or "")
    winner = str(battle_result.get("winner") or "")

    def_after = battle_result.get("defender_remaining") or {}
    def_losses = battle_result.get("defender_losses") or {}
    def_after_total = sum(int(v or 0) for v in (def_after.values() if isinstance(def_after, dict) else []))
    def_loss_total = sum(int(v or 0) for v in (def_losses.values() if isinstance(def_losses, dict) else []))
    def_start_total = def_after_total + def_loss_total
    loss_ratio = _defender_loss_ratio_milli(def_start_total, def_after_total)

    if not _trigger_matches(cfg, attacker_id=attacker_id, winner=winner,
                            def_loss_ratio_milli=loss_ratio):
        return None

    dst_id = str(payload.get("to") or "")
    defender_pid = str(payload.get("defender_id") or "")
    if not dst_id:
        return None
    vdst = (villages.get("villages") or {}).get(dst_id)
    if not isinstance(vdst, dict):
        return None
    blds = vdst.get("buildings")
    if not isinstance(blds, dict):
        return None

    # Strike count (1-based) — this strike is the (existing_count + 1)-th.
    prior = int(st[STRIKE_COUNT_KEY].get(defender_pid, 0) or 0)
    strike_n = prior + 1
    band = _pick_band(cfg, strike_n)
    if not band:
        # No band matched — nothing to apply.
        st[APPLIED_EVENTS_KEY].append(ev_id)
        if len(st[APPLIED_EVENTS_KEY]) > 4000:
            del st[APPLIED_EVENTS_KEY][:-4000]
        return {"applied": False, "reason": "no_band_matched", "strike": strike_n}

    max_downgrades = int(band.get("max_downgrades") or 0)
    siphon_bp = int(band.get("resource_siphon_bp_of_defender") or 0)

    # Downgrade buildings.
    applied_bldg: List[Dict[str, Any]] = []
    for _ in range(max_downgrades):
        entry = _pick_damage_building(cfg, buildings=blds)
        if not entry:
            break
        bkey = str(entry.get("building") or "")
        cur = int(blds.get(bkey) or 0)
        new = max(int(entry.get("floor") or 0), cur - 1)
        if new == cur:
            continue
        blds[bkey] = int(new)
        applied_bldg.append({
            "building": bkey,
            "level_before": cur,
            "level_after": new,
            "reason_key": str(entry.get("reason_key") or ""),
        })

    # Resource siphon.
    resources = vdst.get("resources")
    if not isinstance(resources, dict):
        resources = {}
        vdst["resources"] = resources
    siphoned = _apply_resource_siphon(resources, siphon_bp)

    st[APPLIED_EVENTS_KEY].append(ev_id)
    if len(st[APPLIED_EVENTS_KEY]) > 4000:
        del st[APPLIED_EVENTS_KEY][:-4000]
    if defender_pid:
        st[STRIKE_COUNT_KEY][defender_pid] = strike_n

    return {
        "applied": bool(applied_bldg) or bool(siphoned),
        "event_id": ev_id,
        "defender_village_id": dst_id,
        "defender_player_id": defender_pid,
        "strike": strike_n,
        "band_max_downgrades": max_downgrades,
        "band_siphon_bp": siphon_bp,
        "loss_ratio_milli": int(loss_ratio),
        "buildings_damaged": applied_bldg,
        "resources_siphoned": siphoned,
    }
