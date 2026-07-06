"""World progress / ticker status (v651): the player flow knows if the world is advancing.

Determinism: build_world_progress must NOT read wall-clock — it surfaces mode/tick/last_tick_error
from the deterministic world tick + the ops heartbeat. The client detects "frozen" by watching the tick.
"""

import json
from pathlib import Path

from game.mvp.world_progress_v1 import build_world_progress
from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def test_no_heartbeat_is_unknown_mode(tmp_path: Path):
    wp = build_world_progress(str(tmp_path), world_tick=7)
    assert wp["schema"] == "world_progress_v1"
    assert wp["mode"] == "unknown"
    assert wp["tick"] == 7
    assert wp["last_tick_error"] is None


def test_heartbeat_present_is_ticker_mode_with_error(tmp_path: Path):
    ops = tmp_path / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    (ops / "ticker_heartbeat.json").write_text(
        json.dumps({"schema": "ticker_heartbeat_v1", "tick": 12, "wall_ts": 123.0, "last_error": "BoomError: x"}),
        encoding="utf-8")
    wp = build_world_progress(str(tmp_path), world_tick=12)
    assert wp["mode"] == "ticker"
    assert wp["heartbeat_tick"] == 12
    assert wp["last_tick_error"] == "BoomError: x"


def test_status_exposes_world_progress(tmp_path: Path):
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    write_command(str(wd), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="reg")
    run(str(wd), contract_path=_contract(), ticks=2)
    s = read_status_summary(str(wd), player_id="p1")
    assert (s.get("world_progress") or {}).get("schema") == "world_progress_v1"
    assert (s.get("player_flow") or {}).get("world_progress", {}).get("schema") == "world_progress_v1"


def test_world_progress_is_deterministic(tmp_path: Path):
    a = build_world_progress(str(tmp_path), world_tick=5)
    b = build_world_progress(str(tmp_path), world_tick=5)
    assert a == b
