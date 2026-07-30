"""Building damage on lost NPC retaliation — the fat-tail stake
that makes ignoring an incoming attack cost something you actually
feel (a rebuild lag), beyond the trivial troop-loot losses.

Design (Phase 1 STAKES brief 2026-07-30):
- Before this module, an ignored retaliation cost the tutorial player
  0 troops (none home) and ~36 resources (0.75% of a 1200-cap village)
  = literal zero stakes. Retaliations were "flat as a plank".
- After this module, a lost defense downgrades ONE damageable building
  by 1 level. Building levels are what rebuild QUEUE-blocks — so the
  cost is a build slot + resources, felt as a real setback for the
  player who ignored the ETA countdown.

Semantics:
- Fires ONLY on `attacker_id == "npc_raiders"` (NPC retaliation) AND
  `winner == "attacker"` (defender genuinely lost). Player-vs-player
  battles use the same `_resolve_battle` path but the attacker_id
  won't match, so the mechanic is opt-in-by-source.
- Idempotent by event_id (safe to retry a tick without double damage).
- Deterministic: building pick = priority list order, first level ≥ 1
  building wins. Same event_id → same building. Reproducible in tests.
- Bounded: `max_downgrades_per_event = 1` (config). Player never loses
  the whole village in one strike.
- Safe floors: `hq` never touched; `crop_field` floors at 1 so the
  economy doesn't stall permanently.

Reversibility: level cut is a level cut, not deletion. The player
rebuilds via the normal build queue like any other level change.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


CONFIG_PATH = ("game", "content", "threat", "retaliation_damage_v1.json")
STATE_KEY = "retaliation_damage"
APPLIED_EVENTS_KEY = "applied_events"


def _load_config(repo_root: Path) -> Dict[str, Any]:
    p = Path(repo_root)
    for seg in CONFIG_PATH:
        p = p / seg
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as _e:
        print("[OPS_WARN] retaliation_damage_v1 config unreadable:", str(_e))
        return {"enabled": False, "damage": {}, "trigger": {}}
    if not isinstance(obj, dict):
        return {"enabled": False, "damage": {}, "trigger": {}}
    return obj


def _state(world: Dict[str, Any]) -> Dict[str, Any]:
    rd = world.get(STATE_KEY)
    if not isinstance(rd, dict):
        rd = {}
        world[STATE_KEY] = rd
    rd.setdefault("schema", "retaliation_damage_v1")
    if not isinstance(rd.get(APPLIED_EVENTS_KEY), list):
        rd[APPLIED_EVENTS_KEY] = []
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


def pick_damage_building(cfg: Dict[str, Any], *, buildings: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Deterministic pick: first building in the config priority list whose
    current level is above its floor. Returns the priority-list entry, or
    None if no eligible building exists.

    Determinism comes from the config-order iteration; there is no RNG.
    """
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


def apply_retaliation_damage(
    *,
    world: Dict[str, Any],
    villages: Dict[str, Any],
    event: Dict[str, Any],
    battle_result: Dict[str, Any],
    repo_root: Path,
) -> Optional[Dict[str, Any]]:
    """Apply building damage to the defender village AFTER _resolve_battle
    when the trigger criteria match. Returns a summary dict or None.

    Idempotent by event.id — a re-run on the same event returns None
    without mutating state. Callers may safely retry a tick.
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

    # battle_report_v1 exports defender_remaining + defender_losses (both dicts).
    # Reconstruct start = remaining + losses; safer than relying on a nested field.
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
    if not dst_id:
        return None
    vdst = (villages.get("villages") or {}).get(dst_id)
    if not isinstance(vdst, dict):
        return None
    blds = vdst.get("buildings")
    if not isinstance(blds, dict):
        return None

    dmg_cfg = cfg.get("damage") if isinstance(cfg.get("damage"), dict) else {}
    max_downgrades = int(dmg_cfg.get("max_downgrades_per_event") or 1)
    applied: List[Dict[str, Any]] = []
    for _ in range(max_downgrades):
        entry = pick_damage_building(cfg, buildings=blds)
        if not entry:
            break
        bkey = str(entry.get("building") or "")
        cur = int(blds.get(bkey) or 0)
        new = max(int(entry.get("floor") or 0), cur - 1)
        if new == cur:
            continue
        blds[bkey] = int(new)
        applied.append({
            "building": bkey,
            "level_before": cur,
            "level_after": new,
            "reason_key": str(entry.get("reason_key") or ""),
        })

    st[APPLIED_EVENTS_KEY].append(ev_id)
    if len(st[APPLIED_EVENTS_KEY]) > 4000:
        del st[APPLIED_EVENTS_KEY][:-4000]

    if not applied:
        return {"applied": False, "reason": "no_eligible_building", "event_id": ev_id}
    return {
        "applied": True,
        "event_id": ev_id,
        "defender_village_id": dst_id,
        "loss_ratio_milli": int(loss_ratio),
        "buildings_damaged": applied,
    }
