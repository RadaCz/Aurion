from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def test_idle_penalty_decays_resources(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=100)

    # Enable stagnation (idle penalty) with immediate effect.
    cfg_path = wd / "world_config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg.setdefault("conflict", {}).setdefault("stagnation", {})
    cfg["conflict"]["stagnation"]["enabled"] = True
    cfg["conflict"]["stagnation"]["idle_ticks"] = 0
    cfg["conflict"]["stagnation"]["decay_bp"] = 1000  # 10%
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    # Register player.
    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 1, "y": 1}, client_request_id="idle_reg")
    run_tick(str(wd), contract_path=str(contract_path))

    # Seed resources.
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = next(iter(villages["villages"].keys()))
    villages["villages"][vid].setdefault("resources", {})
    villages["villages"][vid]["resources"].update({"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000})
    (wd / "villages.json").write_text(json.dumps(villages), encoding="utf-8")

    # Tick with no commands -> idle penalty should apply.
    run_tick(str(wd), contract_path=str(contract_path))

    villages2 = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    r = villages2["villages"][vid]["resources"]
    # Production may increase some resources, but idle penalty must hurt at least one.
    assert min(int(r.get("wood") or 0), int(r.get("clay") or 0), int(r.get("iron") or 0), int(r.get("food") or 0)) < 1000
