from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.world_events_v1 import get_active_event
from game.mvp.alliances import create_alliance, join_alliance


def test_world_events_deterministic_selection(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)

    world_path = Path(wd) / "world.json"
    world = json.loads(world_path.read_text(encoding="utf-8"))
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    params["world_events_enabled"] = 1
    params["world_events_cycle_ticks"] = 7
    world["params"] = params
    world_path.write_text(json.dumps(world, sort_keys=True) + "\n", encoding="utf-8")

    w1 = json.loads(world_path.read_text(encoding="utf-8"))
    a = get_active_event(w1, tick=13)
    b = get_active_event(w1, tick=13)
    assert a == b

    # Different bucket -> stable but may differ.
    c = get_active_event(w1, tick=21)
    d = get_active_event(w1, tick=21)
    assert c == d


def test_blood_moon_multiplies_war_capture_points(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)

    # Enable events + set base points.
    world_path = Path(wd) / "world.json"
    world = json.loads(world_path.read_text(encoding="utf-8"))
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    params["world_events_enabled"] = 1
    params["world_events_cycle_ticks"] = 5
    params["war_capture_tile_points"] = 11
    world["params"] = params
    # Make season long enough.
    season = world.get("season") if isinstance(world.get("season"), dict) else {}
    season["end_tick"] = 999
    world["season"] = season
    world_path.write_text(json.dumps(world, sort_keys=True) + "\n", encoding="utf-8")

    # Setup players + alliance for attacker.
    p1 = "p1"
    p2 = "p2"

    write_command(wd, p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "r1")
    write_command(wd, p2, "REGISTER", {"nickname": "P2", "village_name": "V2", "x": 2, "y": 0}, "r2")
    run_tick(wd, "")

    create_alliance(wd, player_id=p2, tag="BBB", name="Beta")
    join_alliance(wd, player_id=p1, tag="BBB")  # defender also in alliance ok

    # Defender claims tile.
    write_command(wd, p1, "CLAIM_TILE", {"x": 1, "y": 0}, "c1")
    run_tick(wd, "")

    # Declare + accept capture_tile war.
    write_command(wd, p2, "WAR_DECLARE", {"defender_id": p1, "goal": "capture_tile"}, "w1")
    run_tick(wd, "")

    wars = json.loads(Path(wd, "wars.json").read_text(encoding="utf-8"))
    wars_map = wars.get("wars")
    assert isinstance(wars_map, dict)
    war_id = sorted(wars_map.keys())[0]

    write_command(wd, p1, "WAR_ACCEPT", {"war_id": war_id}, "w2")
    run_tick(wd, "")

    # Fast-forward until BLOOD_MOON is active, then capture.
    # We search deterministically forward.
    while True:
        wcur = json.loads(world_path.read_text(encoding="utf-8"))
        tcur = int(wcur.get("tick") or 0)
        ev = get_active_event(wcur, tick=tcur)
        if isinstance(ev, dict) and str(ev.get("event_id")) == "BLOOD_MOON":
            break
        # advance one tick (no commands)
        run_tick(wd, "")
        # hard bound to avoid infinite loops
        if tcur > 200:
            raise AssertionError("BLOOD_MOON_NOT_FOUND")

    # Capture at current tick.
    write_command(wd, p2, "CAPTURE_TILE", {"x": 1, "y": 0}, "cap")
    run_tick(wd, "")

    # Validate capture report points_awarded == base * 2.
    rep_dir = Path(wd) / "reports"
    reps = sorted(rep_dir.glob("capture_*.json"))
    assert reps
    last = json.loads(reps[-1].read_text(encoding="utf-8"))
    assert int(last.get("season_points_awarded") or 0) == 22
