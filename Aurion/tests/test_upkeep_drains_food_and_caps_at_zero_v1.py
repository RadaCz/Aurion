from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def test_upkeep_drains_food_and_caps_at_zero_v1() -> None:
    with tempfile.TemporaryDirectory() as td:
        init_workdir(td, seed=1, season_length_ticks=50)

        # Enable upkeep.
        world_p = Path(td) / "world.json"
        world = json.loads(world_p.read_text(encoding="utf-8"))
        params = world.get("params") if isinstance(world.get("params"), dict) else {}
        params["unit_upkeep_enabled"] = 1
        world["params"] = params
        world_p.write_text(json.dumps(world, sort_keys=True) + "\n", encoding="utf-8")

        # Create a village with troops and low food.
        villages_p = Path(td) / "villages.json"
        villages = json.loads(villages_p.read_text(encoding="utf-8"))
        vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
        vid = sorted(vmap.keys())[0]
        v = vmap[vid]
        v.setdefault("troops", {})
        v["troops"]["militia"] = 3
        v["troops"]["archer"] = 1
        v.setdefault("resources", {})
        v["resources"]["food"] = 2
        vmap[vid] = v
        villages["villages"] = vmap
        villages_p.write_text(json.dumps(villages, sort_keys=True) + "\n", encoding="utf-8")

        run_tick(td, "")

        villages2 = json.loads(villages_p.read_text(encoding="utf-8"))
        v2 = villages2["villages"][vid]
        assert int((v2.get("resources") or {}).get("food") or 0) == 0
