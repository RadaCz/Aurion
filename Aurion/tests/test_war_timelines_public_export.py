from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.season_v1 import write_season_end_export
from game.mvp.tick_runner import run_tick


@pytest.fixture
def workdir():
    with tempfile.TemporaryDirectory() as td:
        yield td


def _init_world(workdir: str) -> None:
    Path(workdir, "world.json").write_text(
        json.dumps(
            {
                "schema": "world_v0",
                "seed": "test_seed_war_timelines",
                "tick": 0,
                "season": {"season_id": "S1", "start_tick": 0, "length_ticks": 50},
                "params": {
                    "resource_cap": 2000,
                    "resource_rate_per_tick": 1,
                    "travel_time_ticks": 2,
                    "loot_percent": 0.20,
                    "max_loot_percent": 0.50,
                    "newbie_shield_ticks": 0,
                    "conquer_village_window_start_offset_ticks": 0,
                    "conquer_village_window_end_offset_ticks": 0,
                    "public_leaderboards_enabled": 1,
                    "war_timelines_enabled": 1,
                    "public_timeline_bucket_ticks": 50,
                    "war_conquer_village_points": 11,
                },
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


def _first_village_id(workdir: str, owner_id: str) -> str:
    vdoc = json.loads(Path(workdir, "villages.json").read_text(encoding="utf-8"))
    vmap = vdoc.get("villages")
    assert isinstance(vmap, dict)
    owned = sorted([vid for vid, vv in vmap.items() if isinstance(vv, dict) and str(vv.get("owner_id") or "") == owner_id])
    assert owned
    return owned[0]


def test_war_timelines_public_export(workdir: str) -> None:
    _init_world(workdir)

    p1 = "p1"
    p2 = "p2"

    write_command(workdir, p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "r1")
    write_command(workdir, p2, "REGISTER", {"nickname": "P2", "village_name": "V2", "x": 2, "y": 0}, "r2")
    run_tick(workdir, "")

    # Establish tile control over the defender village tile (0,0).
    write_command(workdir, p2, "CLAIM_TILE", {"x": 1, "y": 0}, "c1")
    run_tick(workdir, "")
    write_command(workdir, p2, "CLAIM_TILE", {"x": 0, "y": 0}, "c2")
    run_tick(workdir, "")

    # Declare + accept conquer_village war.
    write_command(workdir, p2, "WAR_DECLARE", {"defender_id": p1, "goal": "conquer_village"}, "w1")
    run_tick(workdir, "")

    wars = json.loads(Path(workdir, "wars.json").read_text(encoding="utf-8"))
    war_id = sorted((wars.get("wars") or {}).keys())[0]

    write_command(workdir, p1, "WAR_ACCEPT", {"war_id": war_id}, "w2")
    run_tick(workdir, "")

    v1 = _first_village_id(workdir, p1)
    write_command(workdir, p2, "CONQUER_VILLAGE", {"village_id": v1}, "cv1")
    run_tick(workdir, "")

    res = write_season_end_export(workdir)
    assert bool(res.get("ok"))
    export_name = str(res.get("export") or "")
    assert export_name

    export = json.loads(Path(workdir, "exports", export_name).read_text(encoding="utf-8"))
    war_tl = export.get("war_timelines")
    assert isinstance(war_tl, dict)
    wars_list = war_tl.get("wars")
    assert isinstance(wars_list, list)
    assert any(str(w.get("war_id")) == str(war_id) for w in wars_list if isinstance(w, dict))

    pub = Path(workdir, "reports", "war_timelines_public.json")
    assert pub.exists()
