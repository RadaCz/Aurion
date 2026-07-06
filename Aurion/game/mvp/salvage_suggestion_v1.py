"""Salvage suggestion + demo loot hook (Phase E / P668).

Pure read helpers + ensure_demo_salvage_item (IO, quick-route only).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

DEMO_ITEM_ID = "demo_helmet_salvage_v1"


def _read_json(path: Path, default: dict) -> dict:
    if not path.is_file():
        return dict(default)
    obj = json.loads(path.read_text(encoding="utf-8"))
    return obj if isinstance(obj, dict) else dict(default)


def _write_json_atomic(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(canonical_dumps(doc) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)


def _first_hero_id(workdir: Path, player_id: str) -> Optional[str]:
    hd = _read_json(workdir / "heroes.json", {"items": []})
    items = hd.get("items") if isinstance(hd.get("items"), list) else []
    for it in items:
        if isinstance(it, dict) and str(it.get("owner_id") or "") == str(player_id):
            return str(it.get("hero_id") or it.get("id") or "")
    return f"hero_{player_id}"


def compute_salvage_suggestion(*, workdir: str, player_id: str) -> Optional[Dict[str, Any]]:
    """First unequipped equipment item salvable by the player."""
    wd = Path(str(workdir))
    pid = str(player_id)
    hero_id = _first_hero_id(wd, pid)

    inv_path = wd / "inventory.json"
    if inv_path.is_file():
        inv_doc = _read_json(inv_path, {"items": [], "equipped": {}})
        equipped = inv_doc.get("equipped") if isinstance(inv_doc.get("equipped"), dict) else {}
        equipped_ids = {str(v) for v in equipped.values() if v}
        items = inv_doc.get("items") if isinstance(inv_doc.get("items"), list) else []
        for it in sorted(items, key=lambda x: str((x or {}).get("item_id") or "")):
            if not isinstance(it, dict):
                continue
            if str(it.get("type") or "") != "equipment":
                continue
            owner = str(it.get("owner_id") or "")
            if owner and owner != pid:
                continue
            iid = str(it.get("item_id") or "")
            if not iid or iid in equipped_ids:
                continue
            key = str(it.get("key") or "item")
            return {"hero_id": hero_id, "item_id": iid, "item_key": key,
                    "label": f"Rozlož {key} → střepy"}

    hd = _read_json(wd / "heroes.json", {"items": []})
    for hero in hd.get("items") or []:
        if not isinstance(hero, dict) or str(hero.get("owner_id") or "") != pid:
            continue
        hid = str(hero.get("hero_id") or "")
        inv = hero.get("inventory") if isinstance(hero.get("inventory"), list) else []
        for e in inv:
            if not isinstance(e, dict) or str(e.get("type") or "") != "equipment":
                continue
            if bool(e.get("equipped")):
                continue
            iid = str(e.get("item_id") or "")
            if not iid:
                continue
            key = str(e.get("key") or "item")
            return {"hero_id": hid or hero_id, "item_id": iid, "item_key": key,
                    "label": f"Rozlož {key} → střepy"}
    return None


def ensure_demo_salvage_item(*, workdir: str, player_id: str) -> Optional[Dict[str, Any]]:
    """If no salvable item exists, seed one deterministic demo piece (alpha hook)."""
    existing = compute_salvage_suggestion(workdir=workdir, player_id=player_id)
    if existing:
        return existing
    wd = Path(str(workdir))
    pid = str(player_id)
    hero_id = _first_hero_id(wd, pid)
    inv_path = wd / "inventory.json"
    inv_doc = _read_json(inv_path, {"schema": "inventory_v1", "items": [], "equipped": {}})
    items = inv_doc.get("items") if isinstance(inv_doc.get("items"), list) else []
    if not isinstance(items, list):
        items = []
    items.append({
        "item_id": DEMO_ITEM_ID,
        "type": "equipment",
        "key": "helmet_common",
        "slot": "head",
        "rarity": "common",
        "affix": "",
        "qty": 1,
        "owner_id": pid,
        "source": {"kind": "demo_loot_hook"},
    })
    inv_doc["schema"] = "inventory_v1"
    inv_doc["items"] = items
    inv_doc.setdefault("equipped", {})
    _write_json_atomic(inv_path, inv_doc)
    return {"hero_id": hero_id, "item_id": DEMO_ITEM_ID, "item_key": "helmet_common",
            "label": "Rozlož helmet → střepy"}
