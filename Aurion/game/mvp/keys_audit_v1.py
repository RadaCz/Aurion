"""Keys Audit v1 - SSOT writer for key economy events.

This module provides a unified, deterministic writer for key mint/spend/trade events.
All writes are ops-only and best-effort (do not break gameplay).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps

from game.mvp.metrics import key_tier_from_item_id


def _audit_path(workdir: str) -> Path:
    """Return path to keys_audit.jsonl (prefers ops/, falls back to workdir root)."""
    wd = Path(workdir)
    ops_path = wd / "ops" / "keys_audit.jsonl"
    if (wd / "ops").exists() and (wd / "ops").is_dir():
        return ops_path
    return wd / "keys_audit.jsonl"


def _canonicalize_meta(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Canonicalize meta dict: sort keys, ensure JSON-serializable values."""
    if not isinstance(meta, dict):
        return {}
    out: Dict[str, Any] = {}
    for k in sorted(meta.keys()):
        v = meta[k]
        # Convert to JSON-safe types
        if isinstance(v, (str, int, float, bool, type(None))):
            out[str(k)] = v
        elif isinstance(v, dict):
            out[str(k)] = _canonicalize_meta(v)
        elif isinstance(v, list):
            # Convert list elements to safe types
            safe_list: List[Any] = []
            for item in v:
                if isinstance(item, (str, int, float, bool, type(None))):
                    safe_list.append(item)
                elif isinstance(item, dict):
                    safe_list.append(_canonicalize_meta(item))
            out[str(k)] = safe_list
        else:
            # Fallback: stringify
            out[str(k)] = str(v)
    return out


def append_key_audit_event(
    workdir: str,
    *,
    tick: int,
    kind: str,
    player_id: Optional[str],
    item_id: str,
    qty: int,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Append a key audit event to keys_audit.jsonl.
    
    Args:
        workdir: game workdir path
        tick: event tick
        kind: "mint", "spend", or "trade"
        player_id: player ID (None for system events)
        item_id: item ID (e.g., "key/dungeon_t2")
        qty: quantity (positive for all kinds)
        meta: optional metadata dict
    
    Returns:
        dict with ok, path, event keys
    """
    if kind not in ("mint", "spend", "trade"):
        raise AssertionError(f"KEY_AUDIT_INVALID_KIND: kind must be mint|spend|trade, got {kind}")
    
    if qty <= 0:
        raise AssertionError(f"KEY_AUDIT_INVALID_QTY: qty must be positive, got {qty}")
    
    if not str(item_id).startswith("key/dungeon_t"):
        raise AssertionError(f"KEY_AUDIT_INVALID_ITEM: item_id must start with key/dungeon_t, got {item_id}")
    
    # Derive tier
    tier = key_tier_from_item_id(str(item_id))
    
    # Build event
    # Legacy compatibility: older readers expect top-level "type".
    # Keep it alongside schema/kind.
    legacy_type: Optional[str]
    if kind == "mint":
        legacy_type = "KEY_MINTED"
    elif kind == "spend":
        legacy_type = "KEY_BURNED"
    elif kind == "trade":
        legacy_type = "KEY_TRADED"
    else:
        legacy_type = None
    event: Dict[str, Any] = {
        "schema": "key_audit_v1",
        "type": legacy_type,
        "tick": int(tick),
        "kind": str(kind),
        "player_id": str(player_id) if player_id else None,
        "item_id": str(item_id),
        "qty": int(qty),
        "tier": tier if tier else None,
    }
    
    # Add canonicalized meta
    if meta:
        event["meta"] = _canonicalize_meta(meta)
    
    # Write to audit file
    audit_path = _audit_path(str(workdir))
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Append canonical JSON line
    line = canonical_dumps(event) + "\n"
    try:
        with audit_path.open("a", encoding="utf-8") as f:
            f.write(line)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError(f"KEY_AUDIT_WRITE_FAILED: {e}") from e
    
    # Bounded tail: keep last 4000 lines (consistent with existing _append_keys_audit)
    try:
        lines = audit_path.read_text(encoding="utf-8").splitlines()
        if len(lines) > 4000:
            tail = "\n".join(lines[-4000:]) + "\n"
            audit_path.write_text(tail, encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # Bounded tail is best-effort; don't fail on it
        _ = e  # Explicitly acknowledge exception
    
    return {
        "ok": True,
        "path": str(audit_path.relative_to(Path(workdir))).replace("\\", "/"),
        "event": event,
    }


def tail_key_audit(workdir: str, *, limit: int = 50) -> Dict[str, Any]:
    """Read tail of keys_audit.jsonl for API/debugging.
    
    Args:
        workdir: game workdir path
        limit: max number of items to return
    
    Returns:
        dict with ok, items keys
    """
    limit = max(1, min(200, int(limit)))
    
    # Try ops/ first, then root
    wd = Path(workdir)
    audit_path = wd / "ops" / "keys_audit.jsonl"
    if not audit_path.exists():
        audit_path = wd / "keys_audit.jsonl"
    
    if not audit_path.exists():
        return {"ok": True, "items": []}
    
    # Bounded tail read (similar to activity._tail_lines)
    lines: List[str] = []
    try:
        with audit_path.open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            start = max(0, size - 256_000)  # max 256KB tail
            f.seek(start)
            data = f.read()
        if start != 0:
            # drop partial first line
            nl = data.find(b"\n")
            if nl != -1:
                data = data[nl+1:]
        txt = data.decode("utf-8", errors="replace")
        lines = txt.splitlines()
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        try:
            lines = audit_path.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            return {"ok": True, "items": []}
    
    # Parse JSON lines (oldest first, limit)
    items: List[Dict[str, Any]] = []
    # Read from end of file (newest) but collect oldest N
    # Strategy: parse all lines, then take last N (oldest)
    parsed: List[Dict[str, Any]] = []
    for line in lines:
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except (ValueError, TypeError, json.JSONDecodeError) as e:
            raise AssertionError("KEY_AUDIT_PARSE_FAILED") from e
        if not isinstance(ev, dict):
            continue
        parsed.append(ev)
    
    # Return last N items (oldest if we want chronological, but actually we want newest for API)
    # Actually, for API debugging, return newest first (most recent)
    # But user asked for "tail" which typically means newest
    # Let's return newest first (most recent events)
    items = parsed[-limit:] if len(parsed) > limit else parsed
    return {"ok": True, "items": items}
