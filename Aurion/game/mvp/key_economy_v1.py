"""Key Economy v1 - SSOT counters for dungeon key mint/spend/trade.

This module scans existing journals (keys_audit.jsonl, item market, etc.)
and updates world.stats with key economy metrics. It uses a cursor/index
to avoid rescanning full history each tick.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps

from game.mvp.metrics import bump_stats_int, bump_stats_map, key_tier_from_item_id


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _tail_lines(path: Path, *, max_bytes: int = 256_000) -> List[str]:
    """Read a tail slice of a text file and return lines."""
    if not path.exists():
        return []
    try:
        with path.open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            start = max(0, size - int(max_bytes))
            f.seek(start)
            data = f.read()
        if start != 0:
            # drop partial first line
            nl = data.find(b"\n")
            if nl != -1:
                data = data[nl+1:]
        txt = data.decode("utf-8", errors="replace")
        return txt.splitlines()
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        try:
            return path.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            return []


def _load_keys_index(workdir: str) -> Dict[str, Any]:
    """Load ops/keys_index.json cursor."""
    wd = Path(workdir)
    idx_path = wd / "ops" / "keys_index.json"
    if not idx_path.exists():
        return {"schema": "keys_index_v0", "last_tick": 0}
    return _read_json(idx_path, {"schema": "keys_index_v0", "last_tick": 0})


def _save_keys_index(workdir: str, *, last_tick: int) -> None:
    """Save ops/keys_index.json cursor."""
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    idx_path = ops / "keys_index.json"
    idx = {
        "schema": "keys_index_v0",
        "last_tick": int(last_tick),
    }
    idx_path.write_text(canonical_dumps(idx) + "\n", encoding="utf-8")


def scan_key_events_from_sources(workdir: str, *, since_tick: Optional[int] = None) -> Dict[str, Any]:
    """Scan key events from existing sources and return deltas.
    
    Args:
        workdir: game workdir path
        since_tick: only scan events after this tick (None = scan all)
    
    Returns:
        dict with keys_minted, keys_spent, keys_traded (each is dict[item_id, quantity])
    """
    wd = Path(workdir)
    
    keys_minted: Dict[str, int] = {}
    keys_spent: Dict[str, int] = {}
    keys_traded: Dict[str, int] = {}
    
    # Source 1: keys_audit.jsonl (primary SSOT) - try ops/ first, then root
    keys_audit = wd / "ops" / "keys_audit.jsonl"
    if not keys_audit.exists():
        keys_audit = wd / "keys_audit.jsonl"
    
    if keys_audit.exists():
        lines = _tail_lines(keys_audit, max_bytes=512_000)
        for ln in lines:
            if not ln.strip():
                continue
            ev = None
            try:
                ev = json.loads(ln)
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                # Skip malformed JSON lines
                _ = e
            if ev is None or not isinstance(ev, dict):
                continue
            
            # Filter by tick if since_tick provided
            ev_tick = int(ev.get("tick") or 0)
            if since_tick is not None and ev_tick <= int(since_tick):
                continue
            
            # Support both old schema (type + items dict) and new schema (key_audit_v1)
            schema = str(ev.get("schema") or "")
            ev_type = str(ev.get("type") or "")
            ev_kind = str(ev.get("kind") or "")
            
            # New schema: key_audit_v1
            if schema == "key_audit_v1":
                item_id = str(ev.get("item_id") or "")
                qty = int(ev.get("qty") or 0)
                if not item_id.startswith("key/dungeon_t") or qty <= 0:
                    continue
                
                target = None
                if ev_kind == "mint":
                    target = keys_minted
                elif ev_kind == "spend":
                    target = keys_spent
                elif ev_kind == "trade":
                    target = keys_traded
                
                if target is not None:
                    target[str(item_id)] = int(target.get(str(item_id) or 0) or 0) + int(qty)
                continue
            
            # Legacy schema: type + items dict
            items = ev.get("items") if isinstance(ev.get("items"), dict) else {}
            if not isinstance(items, dict):
                continue
            
            target = None
            if ev_type == "KEY_MINTED":
                target = keys_minted
            elif ev_type == "KEY_SPENT":
                target = keys_spent
            elif ev_type == "KEY_TRADED":
                target = keys_traded
            
            if target is None:
                continue
            
            for iid, qty in sorted(items.items(), key=lambda kv: str(kv[0])):
                if not str(iid).startswith("key/dungeon_t"):
                    continue
                try:
                    q = int(qty or 0)
                except (ValueError, TypeError):
                    q = 0
                if q <= 0:
                    continue
                target[str(iid)] = int(target.get(str(iid) or 0) or 0) + int(q)
    
    # Source 2: item market journal (if exists) - already captured in keys_audit but double-check
    # Note: item market already writes to keys_audit.jsonl, so this is redundant but safe
    
    # Source 3: expedition rewards - already captured in keys_audit via mint_items
    
    # Source 4: dungeon entry/resolve - already captured in keys_audit via spend_items
    
    return {
        "keys_minted": keys_minted,
        "keys_spent": keys_spent,
        "keys_traded": keys_traded,
    }


def update_world_key_stats(workdir: str, *, tick: int) -> Dict[str, Any]:
    """Update world.stats with key economy counters from journals.
    
    Uses a persisted cursor (ops/keys_index.json) to avoid rescanning full history.
    
    Args:
        workdir: game workdir path
        tick: current tick
    
    Returns:
        dict with summary of updates applied
    """
    wd = Path(workdir)
    
    # Load cursor
    idx = _load_keys_index(str(workdir))
    last_tick = int(idx.get("last_tick") or 0)
    
    # Scan new events since last_tick
    deltas = scan_key_events_from_sources(str(workdir), since_tick=last_tick)
    
    # Load world.json
    world_path = wd / "world.json"
    world = _read_json(world_path, {"schema": "world_v0", "tick": int(tick), "stats": {}})
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        stats = {}
    
    # Apply deltas to stats
    updates_applied = {
        "minted": 0,
        "spent": 0,
        "traded": 0,
    }
    
    # Process minted
    for iid, qty in sorted(deltas["keys_minted"].items(), key=lambda kv: str(kv[0])):
        bump_stats_int(stats, "keys_minted_total", int(qty))
        tier = key_tier_from_item_id(str(iid))
        if tier:
            bump_stats_map(stats, "keys_minted_by_tier", str(tier), int(qty))
        updates_applied["minted"] += int(qty)
    
    # Process spent
    for iid, qty in sorted(deltas["keys_spent"].items(), key=lambda kv: str(kv[0])):
        bump_stats_int(stats, "keys_spent_total", int(qty))
        tier = key_tier_from_item_id(str(iid))
        if tier:
            bump_stats_map(stats, "keys_spent_by_tier", str(tier), int(qty))
        updates_applied["spent"] += int(qty)
    
    # Process traded
    for iid, qty in sorted(deltas["keys_traded"].items(), key=lambda kv: str(kv[0])):
        bump_stats_int(stats, "keys_traded_total", int(qty))
        tier = key_tier_from_item_id(str(iid))
        if tier:
            bump_stats_map(stats, "keys_traded_by_tier", str(tier), int(qty))
        updates_applied["traded"] += int(qty)
    
    # Update world.json
    world["stats"] = stats
    from game.mvp.metrics import update_world_stats
    update_world_stats(str(workdir), tick=int(tick), updates=stats)
    
    # Update cursor
    _save_keys_index(str(workdir), last_tick=int(tick))
    
    return {
        "ok": True,
        "tick": int(tick),
        "last_tick": int(last_tick),
        "updates": updates_applied,
    }
