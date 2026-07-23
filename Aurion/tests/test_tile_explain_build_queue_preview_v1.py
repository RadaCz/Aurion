from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _get_tile_explain(*, port: int, player_id: str, x: int, y: int):
    st, data, _hdrs = http_json(
        "127.0.0.1",
        port,
        "GET",
        f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
    )
    assert st == 200
    assert isinstance(data, dict)
    return data


def _get_first_village_id(workdir: Path) -> str:
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") if isinstance(villages, dict) else None
    assert isinstance(vmap, dict)
    for vid, v in vmap.items():
        if isinstance(v, dict) and v.get("owner_id") == "tg_1":
            return str(vid)
    raise AssertionError("no village")


def test_tile_explain_build_queue_preview_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    contract = str(wd / "contract.json")
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    vid = _get_first_village_id(wd)

    # 2026-07-23: entry build costs were scaled up — top up the demo village so all five
    # builds enqueue (this test is about the queue_preview projection, not affordability).
    _vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    _vdoc["villages"][vid]["resources"] = {"wood": 800, "clay": 800, "iron": 800, "food": 800}
    (wd / "villages.json").write_text(json.dumps(_vdoc), encoding="utf-8")

    # tx1 starts, tx2..tx5 enqueue -> queue_preview should show top3 queued items
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "lumberyard"}, client_request_id="tx1")
    run_tick(str(wd), contract_path=contract)
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "clay_pit"}, client_request_id="tx2")
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "iron_mine"}, client_request_id="tx3")
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "crop_field"}, client_request_id="tx4")
    write_command(str(wd), "tg_1", "VILLAGE_BUILD_START", {"village_id": vid, "building": "wall"}, client_request_id="tx5")
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    sections = panel.get("sections")
    assert isinstance(sections, list)
    build_secs = [s for s in sections if isinstance(s, dict) and s.get("kind") == "build"]
    assert len(build_secs) == 1
    sec = build_secs[0]
    qp = sec.get("queue_preview")
    assert isinstance(qp, list)
    assert len(qp) == 3
    assert str(qp[0].get("building_key") or "") == "clay_pit"
    assert str(qp[1].get("building_key") or "") == "iron_mine"
    assert str(qp[2].get("building_key") or "") == "crop_field"

    # Each preview item must be player-facing: level_to + ETA + human_hint.
    for it in qp:
        assert isinstance(it, dict)
        assert isinstance(it.get("finish_tick"), int)
        assert isinstance(it.get("duration_ticks"), int)
        assert isinstance(it.get("level_to"), int)
        hh = it.get("human_hint")
        assert isinstance(hh, str) and hh.strip() != ""
