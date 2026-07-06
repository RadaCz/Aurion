import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_granary_increases_food_cap_when_enabled(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    (wd / "contract.json").write_text(json.dumps({}), encoding="utf-8")

    # Enable Sprint-D building effects
    world = _load(wd / "world.json")
    world.setdefault("params", {})
    world["params"]["buildings_d_enabled"] = True
    # Use a known cap
    world["params"]["resource_cap"] = 500
    (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Register player + tick
    write_command(str(wd), player_id="p1", command_type="REGISTER",
                  payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
                  client_request_id="reg1")
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    villages_doc = _load(wd / "villages.json")
    vmap = villages_doc.get("villages") or {}
    vid = next(k for k, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")

    v = vmap[vid]
    v.setdefault("buildings", {})
    v["buildings"]["granary"] = 1
    v.setdefault("resources", {})
    v["resources"]["food"] = 999999
    v["resources"]["wood"] = 999999
    v["resources"]["clay"] = 999999
    v["resources"]["iron"] = 999999

    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Next tick should cap resources; food cap = base(500)+granary(500)=1000; others cap at 500
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    v2 = _load(wd / "villages.json")["villages"][vid]
    assert int(v2["resources"]["food"]) <= 1000
    assert int(v2["resources"]["wood"]) <= 500
    assert int(v2["resources"]["clay"]) <= 500
    assert int(v2["resources"]["iron"]) <= 500
