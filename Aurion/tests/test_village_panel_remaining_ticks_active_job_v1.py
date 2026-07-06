import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _set_village_resources(wd: Path, village_id: str, amount: int) -> None:
    p = wd / "villages.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    vmap = doc.get("villages")
    assert isinstance(vmap, dict) and village_id in vmap
    v = vmap[village_id]
    assert isinstance(v, dict)
    res = v.get("resources")
    if not isinstance(res, dict):
        res = {}
        v["resources"] = res
    for k in ["wood", "clay", "iron", "food"]:
        res[k] = int(amount)
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def test_village_panel_remaining_ticks_active_job_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # tick 1 baseline
    run_tick(str(wd), contract_path=str(contract))

    village_id = "v_001"
    _set_village_resources(wd, village_id, 9999)
    tx = "tx_remaining_ticks_alchemy_1"
    payload = {"village_id": village_id, "recipe_id": "tonic_small"}
    write_command(str(wd), "tg_1", "ALCHEMY_COMBINE", payload, tx)

    # tick 2 processes start
    run_tick(str(wd), contract_path=str(contract))

    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    wt = int(world.get("tick") or 0)
    assert wt > 0

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))
        vhint = obj.get("village_state_hint")
        assert isinstance(vhint, dict)
        panel = vhint.get("village_panel")
        assert isinstance(panel, dict)
        secs = panel.get("sections")
        assert isinstance(secs, list)

        al = [sec for sec in secs if isinstance(sec, dict) and str(sec.get("kind") or "") == "alchemy"]
        assert len(al) == 1
        active = al[0].get("active")
        assert isinstance(active, dict)
        assert bool(active.get("active"))
        ft = active.get("finish_tick")
        rt = active.get("remaining_ticks")
        assert isinstance(ft, int)
        assert isinstance(rt, int)
        assert rt == max(0, int(ft) - int(wt))
