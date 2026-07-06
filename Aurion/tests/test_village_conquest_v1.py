from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import run_tick


@pytest.fixture
def workdir():
    with tempfile.TemporaryDirectory() as td:
        yield td


def _init_world(workdir: str, *, ruins_enabled: int = 0, ruins_delay: int = 3) -> None:
    world = {
        "schema": "world_v0",
        "seed": "test_seed_village_conquest",
        "tick": 0,
        "season": {"season_id": "S1", "start_tick": 0, "length_ticks": 50},
        "params": {
            "resource_cap": 1000,
            "resource_rate_per_tick": 1,
            # Allow conquest immediately in tests.
            "conquer_village_window_start_offset_ticks": 0,
            "conquer_village_window_end_offset_ticks": 0,
            "conquer_village_ruins_enabled": int(ruins_enabled),
            "conquer_village_ruins_resettle_delay_ticks": int(ruins_delay),
            "conquer_village_resource_keep_bp": 3000,
            "newbie_shield_ticks": 0,
        },
    }
    Path(workdir, "world.json").write_text(json.dumps(world, sort_keys=True) + "\n", encoding="utf-8")


def _first_village_id(workdir: str, owner_id: str) -> str:
    vdoc = json.loads(Path(workdir, "villages.json").read_text(encoding="utf-8"))
    vmap = vdoc.get("villages")
    assert isinstance(vmap, dict)
    owned = sorted([vid for vid, vv in vmap.items() if isinstance(vv, dict) and str(vv.get("owner_id") or "") == owner_id])
    assert owned
    return owned[0]


def test_village_conquest_transfers_owner(workdir: str) -> None:
    _init_world(workdir, ruins_enabled=0)

    p1 = "p1"
    p2 = "p2"

    write_command(workdir, p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "r1")
    write_command(workdir, p2, "REGISTER", {"nickname": "P2", "village_name": "V2", "x": 2, "y": 0}, "r2")
    run_tick(workdir, "")

    # p1 claims up to the defender village tile.
    write_command(workdir, p1, "CLAIM_TILE", {"x": 1, "y": 0}, "c1")
    run_tick(workdir, "")
    write_command(workdir, p1, "CLAIM_TILE", {"x": 2, "y": 0}, "c2")
    run_tick(workdir, "")

    # Declare + accept capture_tile war (v1 minimal gate).
    write_command(workdir, p1, "WAR_DECLARE", {"defender_id": p2, "goal": "capture_tile"}, "w1")
    run_tick(workdir, "")

    wars = json.loads(Path(workdir, "wars.json").read_text(encoding="utf-8"))
    wmap = wars.get("wars")
    assert isinstance(wmap, dict)
    war_id = sorted(wmap.keys())[0]

    write_command(workdir, p2, "WAR_ACCEPT", {"war_id": war_id}, "w2")
    run_tick(workdir, "")

    v2 = _first_village_id(workdir, p2)
    write_command(workdir, p1, "CONQUER_VILLAGE", {"village_id": v2}, "cv1")
    run_tick(workdir, "")

    vdoc2 = json.loads(Path(workdir, "villages.json").read_text(encoding="utf-8"))
    vv = vdoc2["villages"][v2]
    assert vv["owner_id"] == p1


def test_village_conquest_ruins_and_resettle(workdir: str) -> None:
    _init_world(workdir, ruins_enabled=1, ruins_delay=2)

    p1 = "p1"
    p2 = "p2"

    write_command(workdir, p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "r1")
    write_command(workdir, p2, "REGISTER", {"nickname": "P2", "village_name": "V2", "x": 2, "y": 0}, "r2")
    run_tick(workdir, "")

    write_command(workdir, p1, "CLAIM_TILE", {"x": 1, "y": 0}, "c1")
    run_tick(workdir, "")
    write_command(workdir, p1, "CLAIM_TILE", {"x": 2, "y": 0}, "c2")
    run_tick(workdir, "")

    write_command(workdir, p1, "WAR_DECLARE", {"defender_id": p2, "goal": "capture_tile"}, "w1")
    run_tick(workdir, "")
    wars = json.loads(Path(workdir, "wars.json").read_text(encoding="utf-8"))
    wmap = wars.get("wars")
    assert isinstance(wmap, dict)
    war_id = sorted(wmap.keys())[0]
    write_command(workdir, p2, "WAR_ACCEPT", {"war_id": war_id}, "w2")
    run_tick(workdir, "")

    v2 = _first_village_id(workdir, p2)
    write_command(workdir, p1, "CONQUER_VILLAGE", {"village_id": v2}, "cv1")
    run_tick(workdir, "")

    vdoc2 = json.loads(Path(workdir, "villages.json").read_text(encoding="utf-8"))
    vv = vdoc2["villages"][v2]
    assert vv.get("owner_id") in (None, "")
    ruins = vv.get("ruins")
    assert isinstance(ruins, dict)
    after = int(ruins.get("resettle_after_tick") or 0)
    assert after >= 1

    # Too early resettle is rejected (no owner change).
    write_command(workdir, p1, "RESETTLE_VILLAGE", {"village_id": v2}, "rv_too_early")
    run_tick(workdir, "")

    # Advance ticks to after the delay.
    for _ in range(3):
        run_tick(workdir, "")

    write_command(workdir, p1, "RESETTLE_VILLAGE", {"village_id": v2}, "rv_ok")
    run_tick(workdir, "")

    vdoc3 = json.loads(Path(workdir, "villages.json").read_text(encoding="utf-8"))
    assert vdoc3["villages"][v2]["owner_id"] == p1
