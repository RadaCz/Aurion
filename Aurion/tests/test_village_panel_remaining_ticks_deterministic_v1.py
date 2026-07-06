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


def _tile_explain_panel_dump(wd: Path) -> str:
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
        return json.dumps(panel, ensure_ascii=False, sort_keys=True)


def test_village_panel_remaining_ticks_deterministic_v1(tmp_path: Path) -> None:
    wd1 = tmp_path / "w1"
    wd2 = tmp_path / "w2"
    wd1.mkdir(parents=True, exist_ok=True)
    wd2.mkdir(parents=True, exist_ok=True)

    for wd in [wd1, wd2]:
        init_workdir(str(wd), seed=1, season_length_ticks=60)
        seed_demo(str(wd))
        (wd / "contract.json").write_text("{}", encoding="utf-8")
        run_tick(str(wd), contract_path=str(wd / "contract.json"))
        _set_village_resources(wd, "v_001", 9999)

    tx = "tx_remaining_ticks_det_1"
    payload = {"village_id": "v_001", "recipe_id": "tonic_small"}

    write_command(str(wd1), "tg_1", "ALCHEMY_COMBINE", payload, tx)
    write_command(str(wd2), "tg_1", "ALCHEMY_COMBINE", payload, tx)

    run_tick(str(wd1), contract_path=str(wd1 / "contract.json"))
    run_tick(str(wd2), contract_path=str(wd2 / "contract.json"))

    d1 = _tile_explain_panel_dump(wd1)
    d2 = _tile_explain_panel_dump(wd2)
    assert d1 == d2
