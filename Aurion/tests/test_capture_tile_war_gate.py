from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
pytestmark = [pytest.mark.gate]

from game.client_writer import write_command
from game.mvp.tick_runner import run_tick

@pytest.fixture
def workdir():
    with tempfile.TemporaryDirectory() as td:
        yield td

def _init_world(workdir: str) -> None:
    Path(workdir, "world.json").write_text(
        json.dumps({"schema": "world_v0", "seed": 1, "tick": 0, "season": {"season_id": "S1", "end_tick": 999}}, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )

def test_capture_tile_requires_active_war(workdir: str) -> None:
    _init_world(workdir)

    p1 = "p1"
    p2 = "p2"

    write_command(workdir, p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "r1")
    write_command(workdir, p2, "REGISTER", {"nickname": "P2", "village_name": "V2", "x": 2, "y": 0}, "r2")
    run_tick(workdir, "")

    # p1 claims a tile adjacent to their village.
    write_command(workdir, p1, "CLAIM_TILE", {"x": 1, "y": 0}, "c1")
    run_tick(workdir, "")

    # p2 tries to capture without war -> must be rejected (no state change).
    write_command(workdir, p2, "CAPTURE_TILE", {"x": 1, "y": 0}, "cap_no_war")
    run_tick(workdir, "")

    tiles = json.loads(Path(workdir, "tiles.json").read_text(encoding="utf-8"))
    assert tiles["owners"]["1,0"] == p1

def test_capture_tile_succeeds_with_capture_tile_war(workdir: str) -> None:
    _init_world(workdir)

    p1 = "p1"
    p2 = "p2"

    write_command(workdir, p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "r1")
    write_command(workdir, p2, "REGISTER", {"nickname": "P2", "village_name": "V2", "x": 2, "y": 0}, "r2")
    run_tick(workdir, "")

    write_command(workdir, p1, "CLAIM_TILE", {"x": 1, "y": 0}, "c1")
    run_tick(workdir, "")

    # Declare + accept capture_tile war
    write_command(workdir, p2, "WAR_DECLARE", {"defender_id": p1, "goal": "capture_tile"}, "w1")
    run_tick(workdir, "")

    wars = json.loads(Path(workdir, "wars.json").read_text(encoding="utf-8"))
    wars_map = wars.get("wars")
    assert isinstance(wars_map, dict)
    war_id = sorted(wars_map.keys())[0]

    write_command(workdir, p1, "WAR_ACCEPT", {"war_id": war_id}, "w2")
    run_tick(workdir, "")

    # Capture
    write_command(workdir, p2, "CAPTURE_TILE", {"x": 1, "y": 0}, "cap")
    run_tick(workdir, "")

    tiles = json.loads(Path(workdir, "tiles.json").read_text(encoding="utf-8"))
    assert tiles["owners"]["1,0"] == p2

    wars2 = json.loads(Path(workdir, "wars.json").read_text(encoding="utf-8"))
    w = wars2["wars"][war_id]
    assert int(w.get("captures_total") or 0) >= 1
