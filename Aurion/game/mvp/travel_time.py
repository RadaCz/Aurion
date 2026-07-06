from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


class TravelTimeError(ValueError):
    """Deterministic travel-time utility errors."""


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise TravelTimeError("units_json_read_failed") from e


def _load_units_db(repo_root: Path) -> Dict[str, Any]:
    units_path = repo_root / "game" / "content" / "units" / "units_v1.json"
    if not units_path.exists():
        raise TravelTimeError("units_data_missing")
    doc = _read_json(units_path)
    if not isinstance(doc, dict):
        raise TravelTimeError("units_doc_not_object")
    units = doc.get("units")
    if not isinstance(units, dict):
        raise TravelTimeError("units_missing_units")
    return units


def build_stack_unit_counts(*, troops: Dict[str, int], militia_gear: Dict[str, int]) -> Dict[str, int]:
    """Return unit_id->count for travel-time.

    - troops: canonical unit ids (e.g. spear_t1)
    - militia_gear: unitgear ids (e.g. unitgear/spear_t1)

    Output is deterministic: keys are strings, values are int >= 0.
    """
    out: Dict[str, int] = {}

    if isinstance(troops, dict):
        for k in sorted(troops.keys()):
            v = troops.get(k)
            if not isinstance(k, str):
                continue
            if not isinstance(v, int):
                continue
            if int(v) <= 0:
                continue
            # Legacy troop keys -> proxy unit ids (deterministic).
            unit_id = str(k)
            if unit_id == "militia":
                unit_id = "sword_t1"
            elif unit_id == "archer":
                unit_id = "archer_t1"
            elif unit_id == "scout":
                unit_id = "scout_t1"
            out[unit_id] = int(out.get(unit_id, 0) or 0) + int(v)

    if isinstance(militia_gear, dict):
        for kg in sorted(militia_gear.keys()):
            vg = militia_gear.get(kg)
            if not isinstance(kg, str):
                continue
            if not isinstance(vg, int):
                continue
            if int(vg) <= 0:
                continue
            unit_id = ""
            if "/" in kg:
                unit_id = str(kg.split("/", 1)[1])
            else:
                unit_id = str(kg)
            if unit_id:
                out[unit_id] = int(out.get(unit_id, 0) or 0) + int(vg)

    return {k: int(out[k]) for k in sorted(out.keys())}


def compute_travel_ticks(*, base_ticks: int, unit_counts: Dict[str, int], repo_root: Path) -> int:
    """Compute deterministic travel ticks using slowest unit speed.

    speed is read from units_v1.json: units[unit_id].base_stats_milli.speed

    travel_ticks = max(1, (base_ticks * 1000) // stack_speed_milli)
    """
    bt = int(base_ticks)
    if bt < 0:
        raise TravelTimeError("base_ticks_negative")
    if bt == 0:
        return 0

    counts = unit_counts if isinstance(unit_counts, dict) else {}
    if not counts:
        return int(bt)

    units_db = _load_units_db(repo_root)

    stack_speed_milli = None
    for unit_id in sorted(counts.keys()):
        c = counts.get(unit_id)
        if not isinstance(unit_id, str):
            continue
        if not isinstance(c, int):
            continue
        if int(c) <= 0:
            continue
        u = units_db.get(unit_id)
        if not isinstance(u, dict):
            raise TravelTimeError(f"unit_not_found:{unit_id}")
        bs = u.get("base_stats_milli")
        if not isinstance(bs, dict):
            raise TravelTimeError(f"unit_base_stats_missing:{unit_id}")
        sp = bs.get("speed")
        if not isinstance(sp, int):
            raise TravelTimeError(f"unit_speed_not_int:{unit_id}")
        sp_i = int(sp)
        if sp_i <= 0:
            raise TravelTimeError(f"unit_speed_nonpositive:{unit_id}")
        if stack_speed_milli is None or sp_i < int(stack_speed_milli):
            stack_speed_milli = sp_i

    if stack_speed_milli is None:
        return int(bt)

    tt = (int(bt) * 1000) // int(stack_speed_milli)
    if tt < 1:
        tt = 1
    return int(tt)
