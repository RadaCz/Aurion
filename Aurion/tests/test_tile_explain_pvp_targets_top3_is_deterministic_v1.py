from __future__ import annotations

import hashlib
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


def _set_troops(*, workdir: Path, owner_id: str, troops: dict[str, int]) -> str:
    villages_path = workdir / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    vid = [k for k, v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == str(owner_id)][0]
    v = vmap.get(vid)
    assert isinstance(v, dict)
    v["troops"] = {str(k): int(troops[k]) for k in sorted(troops.keys())}
    villages_path.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return str(vid)


def _stable_hash_tile_id_int(tile_id: str) -> int:
    tid = str(tile_id or "").strip()
    if not tid:
        return 0
    hx = hashlib.sha256(tid.encode("utf-8")).hexdigest()
    return int(hx[:16], 16)


def test_tile_explain_pvp_targets_top3_is_deterministic_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_UI_PVP_TARGETS", "1")

    repo_root = Path(__file__).parent.parent
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")

    # Arrange: one attacker at (0,0) and three equal-distance targets.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="atk", x=0, y=0, client_request_id="r_atk")
        _register_player(port=port, player_id="t1", x=1, y=0, client_request_id="r_t1")
        _register_player(port=port, player_id="t2", x=0, y=1, client_request_id="r_t2")
        _register_player(port=port, player_id="t3", x=-1, y=0, client_request_id="r_t3")

    run_tick(str(wd), contract_path=contract)
    _set_troops(workdir=wd, owner_id="atk", troops={"militia": 5})

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d1 = _get_tile_explain(port=port, player_id="atk", x=0, y=0)
        d2 = _get_tile_explain(port=port, player_id="atk", x=0, y=0)

        assert d1.get("pvp_targets_top3") == d2.get("pvp_targets_top3")
        top3 = d1.get("pvp_targets_top3")
        assert isinstance(top3, list)
        assert len(top3) == 3
        # Verify stable ordering when distance ties: by stable_hash(tile_id).
        for it in top3:
            assert isinstance(it, dict)
            assert int(it.get("distance") or 0) == 1
            assert isinstance(it.get("tile_id"), str) and str(it.get("tile_id") or "")
        tile_ids = [str(it.get("tile_id") or "") for it in top3]
        expected = sorted(tile_ids, key=lambda tid: (_stable_hash_tile_id_int(tid), tid))
        assert tile_ids == expected
