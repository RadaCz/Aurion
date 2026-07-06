from __future__ import annotations

import json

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


def test_village_panel_build_v2_shows_costs_and_eta_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    contract = str(wd / "contract.json")
    (wd / "contract.json").write_text("{}", encoding="utf-8")
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)

    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    sections = panel.get("sections")
    assert isinstance(sections, list)
    build_sec = [s for s in sections if isinstance(s, dict) and s.get("kind") == "build"][0]

    options = build_sec.get("options")
    assert isinstance(options, list)
    assert len(options) > 0

    one = None
    for o in options:
        if isinstance(o, dict) and bool(o.get("can_start")):
            one = o
            break
    assert isinstance(one, dict)
    cost = one.get("cost")
    assert isinstance(cost, dict)
    for k in ("wood", "clay", "iron", "food"):
        assert k in cost
        assert isinstance(cost.get(k), int)

    dur = one.get("duration_ticks")
    assert isinstance(dur, int)
    assert dur > 0

    # Start one build -> section must show active ETA + human_hint
    village_id = str(data.get("village_id") or "")
    assert village_id
    building_key = str(one.get("key") or "")
    assert building_key
    write_command(
        str(wd),
        player_id="tg_1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": village_id, "building": building_key},
        client_request_id="tx_eta_1",
    )
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data2 = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint2 = data2.get("village_state_hint")
    assert isinstance(hint2, dict)
    panel2 = hint2.get("village_panel")
    assert isinstance(panel2, dict)
    sections2 = panel2.get("sections")
    assert isinstance(sections2, list)
    build_sec2 = [s for s in sections2 if isinstance(s, dict) and s.get("kind") == "build"][0]
    active = build_sec2.get("active")
    assert isinstance(active, dict)
    assert bool(active.get("active")) is True
    assert isinstance(active.get("remaining_ticks"), int)
    hh = active.get("human_hint")
    assert isinstance(hh, str)
    assert hh.strip() != ""
