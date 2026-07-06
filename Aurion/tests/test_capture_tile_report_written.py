from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from aurion_core.canonical_json import canonical_dumps
from game.client_writer import write_command
from game.mvp.tick_runner import run_tick


@pytest.fixture
def workdir():
    with tempfile.TemporaryDirectory() as td:
        yield td


def _init_world(workdir: str) -> None:
    Path(workdir, "world.json").write_text(
        json.dumps(
            {"schema": "world_v0", "seed": "test_seed_capture_report", "tick": 0, "season": {"season_id": "S1", "end_tick": 999}},
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


def test_capture_tile_writes_canonical_report(workdir: str) -> None:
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

    rep_dir = Path(workdir, "reports")
    reports = sorted(rep_dir.glob("capture_*.json"))
    assert reports, "capture report missing"

    txt = reports[0].read_text(encoding="utf-8")
    obj = json.loads(txt)
    # Canonical JSON must be stable (sorted keys, compact) + LF newline.
    assert txt == canonical_dumps(obj) + "\n"
