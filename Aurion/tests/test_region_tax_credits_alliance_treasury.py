from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.alliances import create_alliance, join_alliance


def test_region_tax_credits_alliance_treasury(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=100)

    # Enable region tax.
    cfg_path = wd / "world_config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg.setdefault("conflict", {}).setdefault("region_tax", {})
    cfg["conflict"]["region_tax"]["enabled"] = True
    cfg["conflict"]["region_tax"]["tax_bp"] = 1000  # 10%
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    # Register 3 players in the same region (region_size=10).
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 1, "y": 1}, client_request_id="rtax_reg_p1")
    write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "P2", "village_name": "V2", "x": 2, "y": 1}, client_request_id="rtax_reg_p2")
    write_command(str(wd), player_id="p3", command_type="REGISTER", payload={"nickname": "P3", "village_name": "V3", "x": 3, "y": 1}, client_request_id="rtax_reg_p3")
    run_tick(str(wd), contract_path=str(contract_path))

    # Create alliance AAA and add p3 (AAA should win the region with 2 villages).
    res = create_alliance(workdir=str(wd), player_id="p1", tag="AAA", name="Alliance AAA", client_request_id="rtax_create")
    assert res.get("ok")
    res = join_alliance(workdir=str(wd), player_id="p3", tag="AAA", client_request_id="rtax_join_p3")
    assert res.get("ok")

    # Give p2 some resources so tax can take something.
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vmap = villages["villages"]
    v2 = next(vid for vid, vv in vmap.items() if vv.get("owner_id") == "p2")
    vmap[v2].setdefault("resources", {})
    vmap[v2]["resources"].update({"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000})
    (wd / "villages.json").write_text(json.dumps(villages), encoding="utf-8")

    # Tick to apply region tax.
    run_tick(str(wd), contract_path=str(contract_path))

    alliances = json.loads((wd / "alliances.json").read_text(encoding="utf-8"))
    a = alliances["alliances"]["AAA"]
    tre = a.get("treasury")
    assert isinstance(tre, dict)
    assert int(tre.get("wood") or 0) > 0
    assert int(tre.get("clay") or 0) > 0
