"""P0-3: a first-session player at food=0 must have a reachable food recovery.

The tour trains militia (food upkeep) until food hits 0. TRAIN then rejects with
"build a Farm", but the food-producing building must not itself require food —
otherwise the only escape is worker reallocation (which was the P0-1 freeze).
This locks: the food building (crop_field) is buildable at food=0 without
touching villager allocation.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.economy_costs import build_cost
from game.mvp.tick_runner import init_workdir, run_tick


def _owned_village_id(td: str, owner: str) -> str:
    villages = json.loads(Path(td, "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    for k in sorted(vmap.keys()):
        v = vmap.get(k)
        if isinstance(v, dict) and str(v.get("owner_id") or "") == owner:
            return str(k)
    return ""


def test_food_building_costs_no_food() -> None:
    """A food producer must never require food to build (any level)."""
    for lvl in (1, 2, 5):
        assert build_cost("crop_field", lvl).get("food", 0) == 0
        assert build_cost("farm", lvl).get("food", 0) == 0


def test_first_session_crop_field_buildable_at_zero_food_v1() -> None:
    with tempfile.TemporaryDirectory() as td:
        init_workdir(td, seed=7, season_length_ticks=50)
        seed_demo(td)

        vid = _owned_village_id(td, "tg_1")
        assert vid

        villages_p = Path(td, "villages.json")
        villages = json.loads(villages_p.read_text(encoding="utf-8"))
        v = villages["villages"][vid]
        # First-session dead-end state: militia upkeep drained food to 0, other
        # resources available for the recovery build.
        v.setdefault("troops", {})["militia"] = 3
        v["resources"] = {"wood": 200, "clay": 200, "iron": 200, "food": 0}
        villages_p.write_text(json.dumps(villages, sort_keys=True) + "\n", encoding="utf-8")

        res = write_command(
            td,
            player_id="tg_1",
            command_type="VILLAGE_BUILD_START",
            payload={"village_id": vid, "building": "crop_field"},
            client_request_id="first_session_crop_recovery",
        )
        assert res.get("status") == "ok"

        run_tick(td, "")

        # No insufficient_resources rejection for the recovery build.
        events = [json.loads(ln) for ln in Path(td, "events.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
        for e in events:
            if str(e.get("type") or "") == "COMMAND_REJECTED":
                p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
                assert not (str(p.get("command_type") or "") == "VILLAGE_BUILD_START"
                            and str(p.get("reason") or "") == "insufficient_resources"), \
                    f"food building rejected at food=0: {p}"

        # The build is actually scheduled (reachable action, no worker allocation used).
        villages = json.loads(villages_p.read_text(encoding="utf-8"))
        v = villages["villages"][vid]
        active = v.get("build_active") if isinstance(v.get("build_active"), dict) else {}
        queued = v.get("build_queue") if isinstance(v.get("build_queue"), list) else []
        scheduled = (str(active.get("building") or "") == "crop_field") or \
            any(str(j.get("building") or "") == "crop_field" for j in queued if isinstance(j, dict))
        # Or it already completed this tick (level rose).
        built = int((v.get("buildings") or {}).get("crop_field") or 0) >= 1
        assert scheduled or built, "crop_field recovery build was not scheduled/applied"
