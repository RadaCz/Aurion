from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps
from game.world.map_generator import get_tile
from game.world.map_poi_resolver_v1 import PoiResolverContext


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise AssertionError("UI_MAP_POIS_READ_JSON_FAILED") from e
    return obj if isinstance(obj, dict) else {}


def write_map_pois(
    workdir: str,
    *,
    world_seed: int,
    map_radius: int,
    world: Optional[Dict[str, Any]] = None,
) -> None:
    """Write deterministic map POI snapshot.

    OPS-only output for UI. Scans a bounded square (-R..R, -R..R).
    """
    wd_path = Path(workdir)
    if world is None:
        world = _read_json(wd_path / "world.json")
    poi_ctx = PoiResolverContext.from_world(world if world else {"seed": int(world_seed)})

    try:
        seed_i = int(world_seed)
    except (TypeError, ValueError):
        import hashlib

        h = hashlib.sha256(str(world_seed).encode("utf-8")).hexdigest()
        seed_i = int(h[:16], 16)
    try:
        r = int(map_radius)
    except (ValueError, TypeError) as e:
        raise AssertionError("UI_MAP_POIS_RADIUS_INVALID") from e
    if r < 0:
        raise AssertionError("UI_MAP_POIS_RADIUS_NEGATIVE")
    if r > 50:
        r = 50

    pois: List[Dict[str, Any]] = []
    for y in range(-r, r + 1):
        for x in range(-r, r + 1):
            tile = get_tile(x, y, str(seed_i), poi_context=poi_ctx)
            if not isinstance(tile, dict):
                continue
            poi = tile.get("poi")
            if not isinstance(poi, dict):
                continue
            kind = str(poi.get("kind") or poi.get("type") or "")
            if kind != "dungeon":
                continue
            tier = int(poi.get("tier", 0) or 0)
            category = "Dungeon clue" if tier <= 1 else "Risky dungeon"
            rec = {
                "x": int(x),
                "y": int(y),
                "kind": kind,
                "template_key": str(poi.get("template_key") or poi.get("key") or ""),
                "tier": tier,
                "category": category,
                "headline": f"Tier {tier} ruins — keys & loot inside",
            }
            pois.append(rec)

    pois_sorted = sorted(pois, key=lambda d: (int(d.get("y", 0) or 0), int(d.get("x", 0) or 0), str(d.get("template_key") or "")))
    view = {"schema": "map_pois_v1", "seed": int(seed_i), "radius": int(r), "pois": pois_sorted}

    out_dir = wd_path / "ui"
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "map_pois_v1.json.tmp"
    out = out_dir / "map_pois_v1.json"
    tmp.write_text(canonical_dumps(view), encoding="utf-8")
    tmp.replace(out)
