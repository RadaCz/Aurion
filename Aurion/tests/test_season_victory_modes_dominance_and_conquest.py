from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.season_v1 import write_season_end_export
from game.client_writer import write_command


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_season_victory_mode_dominance_points(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=10)
    (wd / "contract.json").write_text("{}\n", encoding="utf-8")

    # Configure victory mode.
    (wd / "world_config.json").write_text(
        json.dumps({"season": {"victory": {"mode": "dominance_points", "target_score": 20}}}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    # Register players.
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, client_request_id="r1")
    write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "P2", "village_name": "V2", "x": 1, "y": 0}, client_request_id="r2")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Inject dominance points deterministically.
    world = _read_json(wd / "world.json")
    world.setdefault("params", {})
    world["params"]["dominance_enabled"] = True
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        stats = {}
    stats["dominance_points_by_player"] = {"p1": 25, "p2": 10}
    world["stats"] = stats
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    res = write_season_end_export(str(wd))
    assert res.get("ok") is True
    export = _read_json(wd / "exports" / str(res.get("export") or ""))

    v = export.get("victory")
    assert isinstance(v, dict)
    assert v.get("mode") == "dominance_points"
    w = v.get("winner")
    assert isinstance(w, dict)
    assert w.get("player_id") == "p1"
    assert int(w.get("points") or 0) == 25
    assert v.get("reached_target") is True


def test_season_victory_mode_conquest_tiles(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=10)
    (wd / "contract.json").write_text("{}\n", encoding="utf-8")

    (wd / "world_config.json").write_text(
        json.dumps({"season": {"victory": {"mode": "conquest_tiles", "target_score": 2}}}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    # Register players.
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, client_request_id="r1")
    write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "P2", "village_name": "V2", "x": 1, "y": 0}, client_request_id="r2")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    # Inject capture counts deterministically.
    world = _read_json(wd / "world.json")
    stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(stats, dict):
        stats = {}
    stats["tiles_captured_by_player"] = {"p2": 2, "p1": 1}
    stats["tiles_captured_total"] = 3
    world["stats"] = stats
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    res = write_season_end_export(str(wd))
    assert res.get("ok") is True
    export = _read_json(wd / "exports" / str(res.get("export") or ""))
    v = export.get("victory")
    assert isinstance(v, dict)
    assert v.get("mode") == "conquest_tiles"
    w = v.get("winner")
    assert isinstance(w, dict)
    assert w.get("player_id") == "p2"
    assert int(w.get("captures") or 0) == 2
    assert v.get("reached_target") is True
