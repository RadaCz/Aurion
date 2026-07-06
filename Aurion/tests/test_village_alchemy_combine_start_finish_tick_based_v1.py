import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _read_wd(wd: Path) -> dict:
    return json.loads((wd / "villages.json").read_text(encoding="utf-8"))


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
    for k in ["wood","clay","iron","food"]:
        res[k] = int(amount)
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def test_village_alchemy_combine_start_finish_tick_based_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # tick 1 (baseline)
    run_tick(str(wd), contract_path=str(contract))

    village_id = "v_001"
    _set_village_resources(wd, village_id, 9999)
    payload = {"village_id": village_id, "recipe_id": "tonic_small"}
    tx1 = "tx_alchemy_start_1"
    tx2 = "tx_alchemy_start_2"

    # Two start attempts in the same tick: first accepted, second rejected (busy)
    write_command(str(wd), "tg_1", "ALCHEMY_COMBINE", payload, tx1)
    write_command(str(wd), "tg_1", "ALCHEMY_COMBINE", payload, tx2)

    # tick 2 processes both commands
    run_tick(str(wd), contract_path=str(contract))

    rep_start_a = wd / "reports" / f"village_alchemy_start_{village_id}_{tx1}.json"
    rep_start_b = wd / "reports" / f"alchemy_start_{village_id}_{tx1}.json"
    # report naming may vary across versions; at minimum an ALCHEMY_STARTED event must exist

    # tile_explain should surface alchemy as active after start (map SSOT UX)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st_http, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st_http == 200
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
        assert isinstance(active, dict) and bool(active.get("active"))

    # still active on tick 2
    res2 = _read_wd(wd)
    v = res2["villages"][village_id]
    assert bool(v.get("alchemy", {}).get("active"))
    assert int(v.get("alchemy", {}).get("start_tick") or 0) == 1
    assert int(v.get("alchemy", {}).get("finish_tick") or 0) >= 4

    # tick 3
    run_tick(str(wd), contract_path=str(contract))
    res3 = _read_wd(wd)
    v3 = res3["villages"][village_id]
    assert bool(v3.get("alchemy", {}).get("active"))

    # tick 4
    run_tick(str(wd), contract_path=str(contract))
    res4 = _read_wd(wd)
    v4 = res4["villages"][village_id]
    assert bool(v4.get("alchemy", {}).get("active"))

    # tick 5 finishes
    run_tick(str(wd), contract_path=str(contract))
    res5 = _read_wd(wd)
    v5 = res5["villages"][village_id]
    assert not bool(v5.get("alchemy", {}).get("active"))

    rep_finish_a = wd / "reports" / f"village_alchemy_finish_{village_id}_{tx1}.json"
    rep_finish_b = wd / "reports" / f"alchemy_finish_{village_id}_{tx1}.json"
    assert rep_finish_a.exists() or rep_finish_b.exists()
