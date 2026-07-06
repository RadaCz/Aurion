from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

from game.mvp.item_registry import require_registered_item_id, resolve_template
from game.mvp.items import add_items


def mint_items(
    workdir: str,
    *,
    player_id: str,
    items: Dict[str, int],
    source: str,
    source_ref: str,
    tick: int,
) -> Dict[str, Any]:
    """Mint items into player inventory (SSOT).
    
    Gate: keys (key/dungeon_t*) can only be minted from expeditions/dungeons.
    """
    """SSOT mint primitive (faucet enforcement).

    Rules
      - FAIL-CLOSED: every minted item_id must be registered in item_registry_v1.
      - Deterministic: audit lines are canonical JSON.
      - No silent fallback: mint failures raise.

    Side-effects
      - Writes items.json via add_items.
      - Appends OPS-only audit to ops/mint_audit.jsonl (bounded tail).
    """

    pid = str(player_id)
    if not pid:
        raise AssertionError("MINT_PLAYER_ID_EMPTY")
    if not items:
        return {"ok": True, "minted": {}}

    cleaned: Dict[str, int] = {}
    for iid, qty in sorted(items.items()):
        q = int(qty or 0)
        if q <= 0:
            continue
        item_id = str(iid)
        # Gate: keys can only be minted from expeditions/dungeons (SSOT enforcement)
        if item_id.startswith("key/dungeon_t"):
            allowed_key_sources = {"expedition", "dungeon", "dungeon_raid", "pve"}
            if str(source) not in allowed_key_sources:
                raise AssertionError(f"KEY_MINT_FORBIDDEN_SOURCE: key {item_id} can only be minted from {allowed_key_sources}, got {source}")
        # Gate: unitgear can only be minted from craft (SSOT enforcement)
        if item_id.startswith("unitgear/"):
            allowed_unitgear_sources = {"craft"}
            if str(source) not in allowed_unitgear_sources:
                raise AssertionError(f"UNITGEAR_MINT_FORBIDDEN_SOURCE: unitgear {item_id} can only be minted from {allowed_unitgear_sources}, got {source}")
        require_registered_item_id(workdir=workdir, item_id=item_id)
        tpl = resolve_template(item_id)
        if tpl is None:
            raise AssertionError("MINT_REGISTRY_TEMPLATE_MISSING")
        # ItemTemplate.sources is stored as a tuple (deterministic). Accept list/tuple uniformly.
        allowed_sources = list(tpl.sources) if isinstance(tpl.sources, (list, tuple)) else []
        if str(source) not in [str(x) for x in allowed_sources]:
            raise AssertionError("MINT_SOURCE_NOT_ALLOWED")
        cleaned[item_id] = q

    if not cleaned:
        return {"ok": True, "minted": {}}

    res = add_items(workdir=workdir, player_id=pid, items=cleaned)
    if not bool(res.get("ok")):
        raise AssertionError("MINT_ADD_ITEMS_FAILED")

    _append_mint_audit(
        workdir,
        rec={
            "type": "MINT",
            "tick": int(tick),
            "player_id": pid,
            "source": str(source),
            "source_ref": str(source_ref),
            "items": dict(cleaned),
        },
    )

    key_minted: Dict[str, int] = {}
    for iid, qty in sorted(cleaned.items()):
        if str(iid).startswith("key/dungeon_t"):
            key_minted[str(iid)] = int(qty)
    if key_minted:
        # Legacy audit (backward compatibility)
        _append_keys_audit(
            workdir,
            rec={
                "type": "KEY_MINTED",
                "tick": int(tick),
                "player_id": pid,
                "source": str(source),
                "source_ref": str(source_ref),
                "items": dict(key_minted),
            },
        )
        # New unified audit (keys_audit_v1)
        try:
            from game.mvp.keys_audit_v1 import append_key_audit_event
            for iid, qty in sorted(key_minted.items(), key=lambda kv: str(kv[0])):
                append_key_audit_event(
                    workdir=str(workdir),
                    tick=int(tick),
                    kind="mint",
                    player_id=pid,
                    item_id=str(iid),
                    qty=int(qty),
                    meta={"source": str(source), "source_ref": str(source_ref)},
                )
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
            # Best-effort: audit write failure should not break mint
            _ = e  # Explicitly acknowledge exception
        # SSOT world.stats (in-season visibility): keys minted totals.
        from game.mvp.metrics import bump_stats_int, bump_stats_map, key_tier_from_item_id, update_world_stats

        wpath = Path(workdir) / "world.json"
        try:
            wdoc = json.loads(wpath.read_text(encoding="utf-8")) if wpath.exists() else {"schema": "world_v0", "tick": int(tick), "stats": {}}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            wdoc = {"schema": "world_v0", "tick": int(tick), "stats": {}}
        st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
        if not isinstance(st, dict):
            st = {}
        for _iid, _q in sorted(key_minted.items()):
            bump_stats_int(st, "keys_minted_total", int(_q))
            tier = key_tier_from_item_id(str(_iid))
            if tier:
                bump_stats_map(st, "keys_minted_by_tier", str(tier), int(_q))
        update_world_stats(workdir, tick=int(tick), updates=st)

    return {"ok": True, "minted": dict(cleaned)}


def _append_mint_audit(workdir: str, *, rec: Dict[str, Any], keep_last: int = 2000) -> None:
    ops = Path(workdir) / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "mint_audit.jsonl"
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(rec) + "\n")

    # Bounded tail: if file is huge, keep only last N lines deterministically.
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return
    if len(lines) <= int(keep_last):
        return
    tail = "\n".join(lines[-int(keep_last):]) + "\n"
    p.write_text(tail, encoding="utf-8")


def _append_keys_audit(workdir: str, *, rec: Dict[str, Any], keep_last: int = 4000) -> None:
    """OPS-only audit for dungeon keys (mint/spend/trade).

    This file is non-truth and bounded. It is used for season metrics.
    """

    ops = Path(workdir) / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "keys_audit.jsonl"
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(rec) + "\n")

    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return
    if len(lines) <= int(keep_last):
        return
    tail = "\n".join(lines[-int(keep_last):]) + "\n"
    p.write_text(tail, encoding="utf-8")
