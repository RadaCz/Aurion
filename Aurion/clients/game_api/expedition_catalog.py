"""Expedition offer catalog (v715) — read-time enrichment of the content index.

The player-facing hall needs one payload with everything an offer card
shows: title + difficulty (from game/content/expeditions/index.json) plus
duration and an honest reward summary (from each key's template file:
travel_ticks, rewards.success loot/xp, and whether a dungeon key can drop).
Nothing is invented — a field the content lacks is simply absent/False.

Read-only projection over static content; deterministic by construction.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


def _read_json(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None


def _reward_summary(template: Dict[str, Any]) -> Dict[str, Any]:
    success = ((template.get("rewards") or {}).get("success") or {}) if isinstance(template, dict) else {}
    raw_loot = success.get("loot")
    if isinstance(raw_loot, dict):
        loot = raw_loot
    elif isinstance(raw_loot, list) and raw_loot:
        # Weighted-variant form (ruins_07 and newer templates): summarize with the
        # most likely variant (max weight, first on ties) so the offer card shows
        # honest typical loot instead of nothing. Deterministic by construction.
        best = max(
            (v for v in raw_loot if isinstance(v, dict)),
            key=lambda v: int(v.get("weight") or 0),
            default={},
        )
        loot = best.get("loot") if isinstance(best.get("loot"), dict) else {}
    else:
        loot = {}
    xp = int(success.get("xp") or 0)
    # a key reward exists when a key/* item can drop or a key drop table applies
    key = bool(success.get("key_drop_table"))
    for d in success.get("drops") or []:
        items = d.get("items") if isinstance(d, dict) else None
        if isinstance(items, dict) and any(str(k).startswith("key/") for k in items):
            key = True
    return {"loot": {str(k): int(v or 0) for k, v in loot.items()}, "xp": xp, "key": key}


def build_expedition_catalog(*, repo_root: Path) -> Dict[str, Any]:
    """Return {"schema", "items": [{key,title,difficulty,tags,travel_ticks,reward}]}."""
    root = Path(repo_root) / "game" / "content" / "expeditions"
    idx = _read_json(root / "index.json")
    raw_items = idx.get("items") if isinstance(idx, dict) and isinstance(idx.get("items"), list) else []
    items = []
    for it in raw_items:
        if not isinstance(it, dict) or not it.get("key"):
            continue
        key = str(it["key"])
        entry: Dict[str, Any] = {
            "key": key,
            "title": str(it.get("title") or key),
            "difficulty": int(it.get("difficulty") or 0),
            "tags": [str(x) for x in (it.get("tags") or [])],
        }
        tpl = _read_json(root / f"{key}.json")
        if isinstance(tpl, dict):
            if tpl.get("travel_ticks") is not None:
                entry["travel_ticks"] = int(tpl.get("travel_ticks") or 0)
            entry["reward"] = _reward_summary(tpl)
        items.append(entry)
    items.sort(key=lambda e: (e["difficulty"], e["key"]))
    return {"schema": "expedition_catalog_v1", "items": items}
