import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.economy_costs import build_cost
from game.mvp.tick_runner import init_workdir, run_tick


def _find_player_village_id(wd: Path, player_id: str) -> str:
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vmap = villages_doc.get("villages") if isinstance(villages_doc, dict) else None
    assert isinstance(vmap, dict)
    for vid, v in vmap.items():
        if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
            return str(vid)
    raise AssertionError("player village missing")


def test_build_costs_deducted_exactly_once_v1(tmp_path: Path) -> None:
    # Resource ticks also run each tick, so we compare two identical workdirs:
    # - baseline: no build command
    # - build: same starting state + VILLAGE_BUILD_START
    wd0 = tmp_path / "w0"
    wd1 = tmp_path / "w1"
    wd0.mkdir()
    wd1.mkdir()
    init_workdir(str(wd0), seed=1, season_length_ticks=30)
    init_workdir(str(wd1), seed=1, season_length_ticks=30)

    for wd in (wd0, wd1):
        (wd / "contract.json").write_text("{}", encoding="utf-8")
        write_command(
            str(wd),
            player_id="p1",
            command_type="REGISTER",
            payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
            client_request_id="reg1",
        )
        run_tick(str(wd), contract_path=str(wd / "contract.json"))

    vid0 = _find_player_village_id(wd0, "p1")
    vid1 = _find_player_village_id(wd1, "p1")
    assert vid0 and vid1

    costs = build_cost("warehouse", 1)

    def _fund(wd: Path, vid: str) -> None:
        villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
        v = villages_doc["villages"][vid]
        v["resources"] = {
            "wood": int(costs.get("wood", 0)) + 100,
            "clay": int(costs.get("clay", 0)) + 100,
            "iron": int(costs.get("iron", 0)) + 100,
            "food": int(costs.get("food", 0)) + 100,
        }
        (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

    _fund(wd0, vid0)
    _fund(wd1, vid1)

    # Build workdir: send command at the same tick
    write_command(
        str(wd1),
        player_id="p1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": vid1, "building": "warehouse"},
        client_request_id="tx_cost_1",
    )

    run_tick(str(wd0), contract_path=str(wd0 / "contract.json"))
    run_tick(str(wd1), contract_path=str(wd1 / "contract.json"))

    after0 = json.loads((wd0 / "villages.json").read_text(encoding="utf-8"))["villages"][vid0]["resources"]
    after1 = json.loads((wd1 / "villages.json").read_text(encoding="utf-8"))["villages"][vid1]["resources"]
    for k in ("wood", "clay", "iron", "food"):
        assert int(after1.get(k, 0)) == int(after0.get(k, 0)) - int(costs.get(k, 0))

    # Idempotence-by-tx_id is covered by build_queue tests (no duplicate queue/report).
