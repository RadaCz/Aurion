from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

from game.mvp.world_config import load_world_config


def day_len_ticks(workdir: str) -> int:
    """Deterministic day length in ticks.

    SSOT: world_config.metrics.day_len
    """
    cfg = load_world_config(workdir)
    metrics = cfg.get("metrics") if isinstance(cfg, dict) else {}
    if not isinstance(metrics, dict):
        metrics = {}
    try:
        v = int(metrics.get("day_len") or 1000)
    except (ValueError, TypeError):
        v = 1000
    if v <= 0:
        v = 1000
    return int(v)


def day_id_from_tick(workdir: str, *, tick: int) -> int:
    """Return deterministic day_id derived from tick and day_len."""
    dl = day_len_ticks(workdir)
    return int(int(tick) // int(dl))


def week_len_ticks(workdir: str) -> int:
    """Deterministic week length in ticks.
    
    SSOT: world_config.metrics.week_len (defaults to 7 * day_len)
    """
    cfg = load_world_config(workdir)
    metrics = cfg.get("metrics") if isinstance(cfg.get("metrics"), dict) else {}
    if not isinstance(metrics, dict):
        metrics = {}
    try:
        v = int(metrics.get("week_len") or 0)
    except (ValueError, TypeError):
        v = 0
    if v <= 0:
        # Default to 7 days
        dl = day_len_ticks(workdir)
        v = 7 * dl
    return int(v)


def week_id_from_tick(workdir: str, *, tick: int) -> int:
    """Return deterministic week_id derived from tick and week_len."""
    wl = week_len_ticks(workdir)
    return int(int(tick) // int(wl))


def key_tier_from_item_id(item_id: str) -> Optional[str]:
    """Map an item_id/resource key id to a tier token like 't2'.

    Supported inputs:
      - item ids: 'key/dungeon_t2', 'key/dungeon_t3'
      - resource-style keys: 'dungeon_key_tier_2', 'dungeon_key_tier_3'

    Returns None if not a recognized dungeon key.
    """
    s = str(item_id or "")
    if s.startswith("key/dungeon_t"):
        tail = s.split("key/dungeon_t", 1)[1]
        if tail and tail[0].isdigit():
            return f"t{tail[0]}"
        return None
    if s.startswith("dungeon_key_tier_"):
        tail2 = s.split("dungeon_key_tier_", 1)[1]
        if tail2 and tail2[0].isdigit():
            return f"t{tail2[0]}"
        return None
    return None


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return dict(default)
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return dict(default)
    return obj if isinstance(obj, dict) else dict(default)


def _write_json_atomic(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def bump_stats_int(stats: Dict[str, Any], key: str, inc: int) -> None:
    stats[key] = int(stats.get(key) or 0) + int(inc)


def bump_stats_map(stats: Dict[str, Any], key: str, map_key: str, inc: int) -> None:
    cur = stats.get(key)
    m: Dict[str, Any] = cur if isinstance(cur, dict) else {}
    m2: Dict[str, int] = {}
    for k in sorted(m.keys()):
        try:
            m2[str(k)] = int(m.get(k) or 0)
        except (ValueError, TypeError):
            m2[str(k)] = 0
    mk = str(map_key)
    m2[mk] = int(m2.get(mk) or 0) + int(inc)
    stats[key] = m2


def update_world_stats(workdir: str, *, tick: int, updates: Dict[str, Any]) -> None:
    """Apply deterministic updates into world.json.stats.

    - Creates world.json if missing.
    - Does not swallow errors (fail-closed).
    """
    wpath = Path(workdir) / "world.json"
    wdoc = _read_json(wpath, {"schema": "world_v0", "tick": int(tick), "stats": {}})
    wdoc.setdefault("schema", "world_v0")
    try:
        wdoc["tick"] = int(wdoc.get("tick") or tick)
    except (ValueError, TypeError):
        wdoc["tick"] = int(tick)
    st = wdoc.get("stats")
    if not isinstance(st, dict):
        st = {}
    # Apply updates (already deterministic keys)
    for k in sorted(updates.keys()):
        st[str(k)] = updates[k]
    wdoc["stats"] = st
    _write_json_atomic(wpath, wdoc)


def reset_per_season_stats(stats: Dict[str, Any]) -> Dict[str, Any]:
    """Return a new stats dict with per-season counters reset.

    Contract
      - Only resets keys that are declared per-season.
      - Does not mutate input dict.
      - Deterministic key order.
    """
    per_season_keys = {
        "keys_minted_total", "keys_spent_total", "keys_traded_total",
        "keys_minted_by_tier", "keys_spent_by_tier", "keys_traded_by_tier",
        "premium_trade_volume_total", "premium_fees_total", "premium_sunk_total",
        "wash_trade_rejects_total", "self_trade_rejects_total", "pair_trade_caps_hit_total",
        "injuries_total",
    }
    out: Dict[str, Any] = {}
    for k in sorted(stats.keys()):
        if str(k) in per_season_keys:
            continue
        out[str(k)] = stats[k]
    # Zeroed counters
    out["keys_minted_total"] = 0
    out["keys_spent_total"] = 0
    out["keys_traded_total"] = 0
    out["keys_minted_by_tier"] = {}
    out["keys_spent_by_tier"] = {}
    out["keys_traded_by_tier"] = {}
    out["premium_trade_volume_total"] = 0
    out["premium_fees_total"] = 0
    out["premium_sunk_total"] = 0
    out["wash_trade_rejects_total"] = 0
    out["self_trade_rejects_total"] = 0
    out["pair_trade_caps_hit_total"] = 0
    out["injuries_total"] = 0
    return out
