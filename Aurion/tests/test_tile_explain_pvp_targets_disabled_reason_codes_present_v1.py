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


def _set_troops(*, workdir: Path, owner_id: str, troops: dict[str, int]) -> None:
    villages_path = workdir / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    vid = [k for k, v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == str(owner_id)][0]
    v = vmap.get(vid)
    assert isinstance(v, dict)
    v["troops"] = {str(k): int(troops[k]) for k in sorted(troops.keys())}
    villages_path.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def test_tile_explain_pvp_targets_disabled_reason_codes_present_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_UI_PVP_TARGETS", "1")

    repo_root = Path(__file__).parent.parent
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="atk", x=0, y=0, client_request_id="r_atk")
        _register_player(port=port, player_id="t1", x=2, y=0, client_request_id="r_t1")

    run_tick(str(wd), contract_path=contract)

    # Force no troops to validate disabled reason codes.
    _set_troops(workdir=wd, owner_id="atk", troops={"militia": 0})

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d = _get_tile_explain(port=port, player_id="atk", x=0, y=0)

        assert isinstance(d.get("disabled_reason_code"), str)
        assert str(d.get("disabled_reason_code") or "")
        assert "pvp_targets_top3" in d
        top3 = d.get("pvp_targets_top3")
        assert isinstance(top3, list)
        # Even when empty, contract is that the field exists.
        for it in top3:
            assert isinstance(it, dict)
            assert isinstance(it.get("disabled_reason_code"), str)
            assert str(it.get("disabled_reason_code") or "")
