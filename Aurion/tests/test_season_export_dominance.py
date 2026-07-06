from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.season_v1 import write_season_end_export
from game.client_writer import write_command


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_season_end_export_includes_dominance_section(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=10)

    # Minimal contract (some tests pass an empty contract).
    (wd / "contract.json").write_text("{}\n", encoding="utf-8")

    # Register two players so export has context.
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
    stats["dominance_sources_total"] = {"market_volume_units": 35}
    world["stats"] = stats
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    res = write_season_end_export(str(wd))
    assert res.get("ok") is True
    out_name = str(res.get("export") or "")
    assert out_name
    export = _read_json(wd / "exports" / out_name)
    dom = export.get("dominance")
    assert isinstance(dom, dict)
    assert dom.get("schema") == "dominance_v1"
    top10 = dom.get("top10")
    assert isinstance(top10, list)
    assert top10 and top10[0].get("player_id") == "p1"
