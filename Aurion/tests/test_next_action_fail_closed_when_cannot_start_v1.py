from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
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


def _force_rich_resources(*, workdir: Path, owner_id: str) -> str:
    villages_path = workdir / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    vid = [k for k, v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == str(owner_id)][0]
    v = vmap.get(vid)
    assert isinstance(v, dict)
    v["resources"] = {"wood": 10_000, "clay": 10_000, "iron": 10_000, "food": 10_000}
    villages_path.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return str(vid)


def test_next_action_fail_closed_when_cannot_start_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
    run_tick(str(wd), contract_path=contract)
    vid = _force_rich_resources(workdir=wd, owner_id="tg_1")

    # Start a build to make the build section busy.
    write_command(
        str(wd),
        player_id="tg_1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": vid, "building": "warehouse"},
        client_request_id="tx_busy_1",
    )
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)

    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    assert panel.get("schema") == "village_panel_v2"
    secs = panel.get("sections")
    assert isinstance(secs, list)
    na = [s for s in secs if isinstance(s, dict) and s.get("kind") == "next_action"][0]
    assert na.get("schema") == "village_panel_next_action_v1"
    assert bool(na.get("can_start")) is False
    assert na.get("cta") is None
    assert isinstance(na.get("human_hint"), str) and str(na.get("human_hint") or "")
