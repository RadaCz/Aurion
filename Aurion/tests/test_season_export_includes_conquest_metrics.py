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
            {"schema": "world_v0", "seed": "test_seed_season_conquest", "tick": 0, "season": {"season_id": "S1", "end_tick": 999}},
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


def test_season_export_includes_conquest_metrics(workdir: str) -> None:
    _init_world(workdir)

    p1 = "p1"
    p2 = "p2"

    write_command(workdir, p1, "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "r1")
    write_command(workdir, p2, "REGISTER", {"nickname": "P2", "village_name": "V2", "x": 2, "y": 0}, "r2")
    run_tick(workdir, "")

    write_command(workdir, p1, "CLAIM_TILE", {"x": 1, "y": 0}, "c1")
    run_tick(workdir, "")

    write_command(workdir, p2, "WAR_DECLARE", {"defender_id": p1, "goal": "capture_tile"}, "w1")
    run_tick(workdir, "")

    wars = json.loads(Path(workdir, "wars.json").read_text(encoding="utf-8"))
    war_id = sorted((wars.get("wars") or {}).keys())[0]

    write_command(workdir, p1, "WAR_ACCEPT", {"war_id": war_id}, "w2")
    run_tick(workdir, "")

    write_command(workdir, p2, "CAPTURE_TILE", {"x": 1, "y": 0}, "cap")
    run_tick(workdir, "")

    res = write_season_end_export(workdir)
    assert bool(res.get("ok"))
    export_name = str(res.get("export") or "")
    assert export_name

    export = json.loads(Path(workdir, "exports", export_name).read_text(encoding="utf-8"))
    conquest = export.get("conquest")
    assert isinstance(conquest, dict)
    assert int(conquest.get("tiles_captured_total") or 0) >= 1
    top10 = conquest.get("top10_capturers")
    assert isinstance(top10, list)
