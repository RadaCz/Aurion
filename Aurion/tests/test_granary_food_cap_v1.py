"""Village Depth Wave 1, Task 2 (owner-approved 2026-07-12): "varianta A
(+500/level), odpoj od sdileneho flagu" -- Granary raises the food cap by
500 per level, decoupled from world.params.buildings_d_enabled (that flag
stays scoped to the unrelated Sprint-D effects: smelter/tannery production,
market_hall fee reduction).
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary
from game.mvp.tick_runner import init_workdir, run_tick


def _read(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _write(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def _player_village_id(vdoc: dict, pid: str) -> str:
    for vid, v in (vdoc.get("villages") or {}).items():
        if isinstance(v, dict) and str(v.get("owner_id") or "") == pid:
            return str(vid)
    raise AssertionError("player village not found")


def _food_after_one_tick_with_granary(tmp_path: Path, name: str, granary_lvl: int) -> tuple[int, int]:
    """Returns (food, wood) after flooding resources and running one tick."""
    wd = tmp_path / name
    init_workdir(str(wd), seed=1, season_length_ticks=50)
    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    world = _read(wd / "world.json")
    world.setdefault("params", {})
    # buildings_d_enabled left False/absent on purpose -- granary must not need it.
    world["params"]["buildings_d_enabled"] = False
    world["params"]["resource_cap"] = 500
    _write(wd / "world.json", world)

    write_command(str(wd), player_id="p1", command_type="REGISTER",
                  payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="reg1")
    run_tick(str(wd), contract_path=str(contract_path))

    vdoc = _read(wd / "villages.json")
    vid = _player_village_id(vdoc, "p1")
    v = vdoc["villages"][vid]
    v.setdefault("buildings", {})["granary"] = granary_lvl
    v.setdefault("resources", {})
    v["resources"]["food"] = 999999
    v["resources"]["wood"] = 999999
    _write(wd / "villages.json", vdoc)

    run_tick(str(wd), contract_path=str(contract_path))

    v2 = _read(wd / "villages.json")["villages"][vid]
    return int(v2["resources"]["food"]), int(v2["resources"]["wood"])


def test_granary_raises_real_food_cap_without_shared_flag(tmp_path: Path) -> None:
    # Same upkeep in both runs (identical fresh village) -- the only variable
    # is granary level, so any food delta beyond noise must come from the cap.
    food_no_granary, wood_no_granary = _food_after_one_tick_with_granary(tmp_path, "wd_base", 0)
    food_with_granary, wood_with_granary = _food_after_one_tick_with_granary(tmp_path, "wd_gran", 2)

    # base(500) + granary(2)*500 = 1500 for food; wood is untouched by granary.
    # Tolerance leaves room for the pre-existing storage-tax ratchet, which
    # skims a small % proportional to each resource's own (now different) cap.
    assert food_with_granary - food_no_granary >= 950
    assert wood_with_granary == wood_no_granary <= 500


def test_building_effects_expose_food_cap_separate_from_resource_cap(tmp_path: Path) -> None:
    wd = tmp_path / "wd2"
    init_workdir(str(wd), seed=1, season_length_ticks=50)
    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    write_command(str(wd), player_id="p1", command_type="REGISTER",
                  payload={"nickname": "P1", "village_name": "V1", "x": 1, "y": 1},
                  client_request_id="reg1")
    run_tick(str(wd), contract_path=str(contract_path))

    status = read_status_summary(str(wd), "p1")
    vid = status.get("village_id")
    vdoc = _read(wd / "villages.json")
    vdoc["villages"][vid].setdefault("buildings", {})["granary"] = 3
    _write(wd / "villages.json", vdoc)

    status2 = read_status_summary(str(wd), "p1")
    eff = status2.get("village", {}).get("building_effects", {})
    assert "food_cap" in eff, "building_effects must expose a food_cap separate from resource_cap"
    assert int(eff["food_cap"]) == int(eff["resource_cap"]) + 3 * 500
