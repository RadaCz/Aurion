from __future__ import annotations

"""Beta onboarding helpers.

Creates a small deterministic demo world for local runs.
This is intentionally simple and file-based.
"""

import json
from pathlib import Path
from typing import Any, Dict


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        obj = json.load(f)
    return obj if isinstance(obj, dict) else {}

def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=True)


def seed_demo(workdir: str) -> None:
    """Seed two demo players (tg_1, tg_2) and one village each.

    Intended for one-click onboarding during beta local testing.
    """
    wd = Path(workdir)
    players_p = wd / "players.json"
    villages_p = wd / "villages.json"
    occ_p = wd / "occupied_tiles.json"
    meta_p = wd / "world_meta.json"
    heroes_p = wd / "heroes.json"

    players = _read_json(players_p)
    villages = _read_json(villages_p)
    occ = _read_json(occ_p)
    meta = _read_json(meta_p)
    heroes = _read_json(heroes_p)

    players.setdefault("schema", "players_v0")
    villages.setdefault("schema", "villages_v0")
    ps = players.setdefault("players", {})
    vs = villages.setdefault("villages", {})
    om = occ.setdefault("occupied", {})
    occ.setdefault("schema", "occupancy_v1")
    meta.setdefault("schema", "world_meta_v1")
    meta.setdefault("world_seed", "1")
    meta.setdefault("next_village_seq", 1)

    # ALPHA: seed simple heroes (1 per demo player)
    heroes.setdefault("schema", "heroes_v1")
    hitems = heroes.setdefault("items", [])
    if not isinstance(hitems, list):
        hitems = []
        heroes["items"] = hitems

    for uid in (1, 2):
        pid = f"tg_{uid}"
        # place demo villages deterministically
        x = 0 if uid == 1 else 3
        y = 0

        if pid not in ps:
            ps[pid] = {"name": pid, "created_tick": 0, "processed_requests": [], "status": "ACTIVE"}
        # ensure stable player XY + travel defaults (SSOT-compatible)
        pstate = ps[pid] if isinstance(ps.get(pid), dict) else {"name": pid}
        ps[pid] = pstate
        pstate["x"] = int(pstate.get("x", x))
        pstate["y"] = int(pstate.get("y", y))
        if not isinstance(pstate.get("travel"), dict):
            pstate["travel"] = {}
        t = pstate["travel"]
        t.setdefault("active", False)
        t.setdefault("job_id", None)
        t.setdefault("from", {"x": int(pstate["x"]), "y": int(pstate["y"])})
        t.setdefault("to", {"x": int(pstate["x"]), "y": int(pstate["y"])})
        t.setdefault("start_tick", 0)
        t.setdefault("arrive_tick", 0)

        vid = f"v_{uid:03d}"
        if vid not in vs:
            vs[vid] = {
                "name": f"Demo_{uid}",
                "owner_id": pid,
                "x": x,
                "y": y,
                # Demo worlds must have enough starting food to exercise
                # village-scoped actions in tests (e.g. tonic_small alchemy).
                # Provide enough baseline resources so deterministic demo/test
                # actions (BUILD, alchemy) can start without introducing
                # environmental flags.
                "resources": {"wood": 50, "clay": 50, "iron": 50, "food": 20},
                "buildings": {"hq": 1, "barracks": 0, "farm": 0, "scout_hut": 0},
                "troops": {"militia": 0},
                "build_queue": [],
                "train_queue": [],
            }
        om[f"{x},{y}"] = vid

        hero_id = f"hero_{pid}"
        if not any(isinstance(it, dict) and it.get("hero_id") == hero_id for it in hitems):
            hitems.append({
                "hero_id": hero_id,
                "owner_id": pid,
                "class": "warrior" if uid == 1 else "rogue",
                "level": 1,
                "stats": {"str": 2, "dex": 1, "int": 1},
                "xp": 0,
                "fatigue": 0,
                "inventory": [],
            })

    # bump next village seq beyond demo ids beyond demo ids
    try:
        meta["next_village_seq"] = max(int(meta.get("next_village_seq", 1)), 3)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        meta["next_village_seq"] = 3

    # BUILD is a legacy command path. Demo seeds enable it explicitly so legacy
    # flows can be regression-tested without env flags.
    world_p = wd / "world.json"
    world = _read_json(world_p)
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    params["legacy_build_enabled"] = True
    world["params"] = params
    _write_json(world_p, world)

    _write_json(players_p, players)
    _write_json(villages_p, villages)
    _write_json(occ_p, occ)
    _write_json(meta_p, meta)
    _write_json(heroes_p, heroes)