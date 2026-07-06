from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.world_events_v1 import get_active_event


def test_harvest_fest_adds_raid_loot_eff_bonus(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)

    world_path = Path(wd) / "world.json"
    villages_path = Path(wd) / "villages.json"

    world = json.loads(world_path.read_text(encoding="utf-8"))
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    params["world_events_enabled"] = 1
    params["world_events_cycle_ticks"] = 5
    params["pvp_raid_enabled"] = 1
    params["speed_travel_enabled"] = 0
    params["raid_sink_bp"] = 500
    params["raid_loot_per_power"] = 10
    world["params"] = params
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    season["season_id"] = "TESTSEASON"
    season["end_tick"] = 999
    world["season"] = season
    world_path.write_text(json.dumps(world, sort_keys=True) + "\n", encoding="utf-8")

    # Register two players with adjacent villages.
    p1 = "p1"
    p2 = "p2"
    write_command(wd, p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "r1")
    write_command(wd, p2, "REGISTER", {"nickname": "P2", "village_name": "V2", "x": 1, "y": 0}, "r2")
    run_tick(wd, "")

    # Give attacker troops (unit_id must exist in units DB).
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)

    attacker_vid = ""
    defender_vid = ""
    for vid, v in sorted(vmap.items()):
        if not isinstance(v, dict):
            continue
        oid = str(v.get("owner_id") or "")
        if oid == p1 and not attacker_vid:
            attacker_vid = str(vid)
        if oid == p2 and not defender_vid:
            defender_vid = str(vid)
    assert attacker_vid and defender_vid

    v_att = vmap.get(attacker_vid)
    v_def = vmap.get(defender_vid)
    assert isinstance(v_att, dict) and isinstance(v_def, dict)
    v_att["troops"] = {"militia": 20}
    v_def["troops"] = {}
    v_def["resources"] = {"wood": 500, "clay": 500, "iron": 500, "food": 500}
    villages_path.write_text(json.dumps(villages, sort_keys=True) + "\n", encoding="utf-8")

    # Advance until HARVEST_FEST is active.
    while True:
        wcur = json.loads(world_path.read_text(encoding="utf-8"))
        tcur = int(wcur.get("tick") or 0)
        ev = get_active_event(wcur, tick=tcur)
        if isinstance(ev, dict) and str(ev.get("event_id")) == "HARVEST_FEST":
            break
        run_tick(wd, "")
        if tcur > 200:
            raise AssertionError("HARVEST_FEST_NOT_FOUND")

    # RAID attack.
    write_command(
        wd,
        p1,
        "ATTACK",
        {
            "from_village_id": attacker_vid,
            "to_village_id": defender_vid,
            "troops": {"militia": 10},
            "intent": "raid",
        },
        "a1",
    )

    # Run enough ticks for arrival + resolve.
    for _ in range(20):
        run_tick(wd, "")

    reps = sorted((Path(wd) / "reports").glob("raid_*.json"))
    assert reps
    rep = json.loads(reps[-1].read_text(encoding="utf-8"))

    # Event must contribute additive +500bp.
    assert int(rep.get("loot_eff_bonus_bp") or 0) == 500
    assert int(rep.get("loot_eff_bp") or 0) >= 10500
