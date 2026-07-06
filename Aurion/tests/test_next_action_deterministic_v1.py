from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _register_player(*, port: int, player_id: str, x: int, y: int, client_request_id: str) -> None:
    st, _, _hdrs = http_json(
        "127.0.0.1",
        port,
        "POST",
        "/api/game/register",
        body={
            "player_id": player_id,
            "nickname": player_id,
            "village_name": f"V_{player_id}",
            "x": int(x),
            "y": int(y),
            "client_request_id": client_request_id,
        },
    )
    assert st == 202


def _get_tile_explain(*, port: int, player_id: str, x: int, y: int) -> dict:
    st, data, _hdrs = http_json(
        "127.0.0.1",
        port,
        "GET",
        f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
    )
    assert st == 200
    assert isinstance(data, dict)
    return data


def _force_rich_resources(*, workdir: Path, owner_id: str) -> None:
    villages_path = workdir / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    vid = [k for k, v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == str(owner_id)][0]
    v = vmap.get(vid)
    assert isinstance(v, dict)
    v["resources"] = {"wood": 10_000, "clay": 10_000, "iron": 10_000, "food": 10_000}
    villages_path.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def _extract_next_action(*, workdir: Path) -> dict:
    with start_game_api_server(workdir=str(workdir)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    assert panel.get("schema") == "village_panel_v2"
    secs = panel.get("sections")
    assert isinstance(secs, list)
    na = [s for s in secs if isinstance(s, dict) and s.get("kind") == "next_action"][0]
    assert isinstance(na, dict)
    return na


def test_next_action_deterministic_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    wd1 = tmp_path / "w1"
    wd2 = tmp_path / "w2"
    wd1.mkdir()
    wd2.mkdir()
    init_workdir(str(wd1), seed=1, season_length_ticks=30)
    init_workdir(str(wd2), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd1)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
    with start_game_api_server(workdir=str(wd2)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd1), contract_path=contract)
    run_tick(str(wd2), contract_path=contract)
    _force_rich_resources(workdir=wd1, owner_id="tg_1")
    _force_rich_resources(workdir=wd2, owner_id="tg_1")

    na1 = _extract_next_action(workdir=wd1)
    na2 = _extract_next_action(workdir=wd2)
    assert na1 == na2
