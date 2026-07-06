"""GET /api/game/village — extracted from service.py (vid query, village_view_v1)."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs


def handle_village_get(handler: Any, path: str, u: Any) -> bool:
    if path != "/api/game/village":
        return False
    from game.world.map_generator import get_tile

    q = parse_qs(u.query)
    vid = (q.get("vid") or [""])[0]
    if not vid:
        handler._send_json(400, {"error": "missing_vid"})
        return True
    vdoc = handler._load_json("villages.json", {"schema": "villages_v0", "villages": {}})
    vs = (vdoc.get("villages") or {}) if isinstance(vdoc, dict) else {}
    v = vs.get(vid) if isinstance(vs, dict) else None
    if not isinstance(v, dict):
        handler._send_json(200, {"exists": False, "error": "unknown_village", "village_id": str(vid)})
        return True
    w = handler._load_world()
    params = (w.get("params") or {}) if isinstance(w, dict) else {}
    b = (v.get("buildings") or {}) if isinstance(v.get("buildings"), dict) else {}
    base_cap = int(params.get("resource_cap", 500) or 500)
    wh = int(b.get("warehouse", 0) or 0)
    bonus = int((v.get("storage_bonus", 0) or 0))
    cap = base_cap + wh * 200 + bonus
    rate = int(params.get("resource_rate_per_tick", 5) or 5)
    prod = {"wood": rate, "clay": rate, "iron": rate, "food": rate}
    try:
        vx, vy = int(v.get("x") or 0), int(v.get("y") or 0)
    except (OSError, UnicodeDecodeError, ValueError):
        vx, vy = 0, 0
    fields_tiles = []
    for fdy in (-1, 0, 1):
        row = []
        for fdx in (-1, 0, 1):
            ft = get_tile(int(vx) + int(fdx), int(vy) + int(fdy), str((handler._load_world() or {}).get("seed") or 1))
            r = ft.get("resources") if isinstance(ft, dict) else None
            row.append({
                "x": int(ft.get("x") or 0),
                "y": int(ft.get("y") or 0),
                "terrain_type": str(ft.get("terrain_type") or ""),
                "resources": (r if isinstance(r, dict) else {}),
            })
        fields_tiles.append(row)
    fields = {"schema": "fields_window_v1", "radius": 1, "tiles": fields_tiles}

    handler._send_json(200, {
        "schema": "village_view_v1",
        "village_id": vid,
        "owner_id": v.get("owner_id"),
        "x": v.get("x"),
        "y": v.get("y"),
        "resources": v.get("resources"),
        "troops": v.get("troops"),
        "buildings": b,
        "storage_cap": cap,
        "production_per_tick": prod,
        "villagers": (v.get("villagers") if isinstance(v.get("villagers"), dict) else None),
        "fields": fields,
    })
    return True
