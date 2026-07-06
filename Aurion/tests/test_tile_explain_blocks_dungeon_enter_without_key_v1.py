import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _set_player_xy(wd: Path, pid: str, x: int, y: int) -> None:
    p = wd / "players.json"
    doc = json.loads(p.read_text("utf-8"))
    players = doc.get("players") if isinstance(doc, dict) else None
    assert isinstance(players, dict)
    pl = players.get(pid)
    assert isinstance(pl, dict)
    pl["x"] = int(x)
    pl["y"] = int(y)
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n", "utf-8")


def test_tile_explain_blocks_dungeon_enter_without_key_v1(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # Create player (no dungeon key in inventory by default).
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={
                "player_id": "p1",
                "type": "REGISTER",
                "payload": {"nickname": "P1", "village_name": "V", "x": 0, "y": 0},
                "client_request_id": "reg1",
            },
        )
        assert st == 200 and obj.get("status") == "ok"

    # Apply REGISTER into SSOT.
    run_tick(str(wd), contract_path=contract)

    # Find a deterministic tier>=3 dungeon tile.
    world = json.loads((wd / "world.json").read_text("utf-8"))
    seed = str(world.get("seed") or 1)
    found = None
    for x in range(-50, 51):
        for y in range(-50, 51):
            t = get_tile(x, y, seed)
            poi = t.get("poi") if isinstance(t, dict) else None
            if not isinstance(poi, dict):
                continue
            if str(poi.get("type") or "") != "dungeon":
                continue
            try:
                tier = int(poi.get("tier") or 1)
            except (OSError, ValueError, TypeError):
                tier = 1
            if tier >= 3:
                found = (x, y, tier)
                break
        if found:
            break
    assert found is not None

    x, y, tier = found
    _set_player_xy(wd, "p1", int(x), int(y))

    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st2, obj2, _hdrs2 = http_json(
            "127.0.0.1",
            port2,
            "GET",
            f"/api/game/map/tile_explain?player_id=p1&x={int(x)}&y={int(y)}",
        )
        assert st2 == 200
        assert obj2.get("schema") == "tile_explain_v1"

        actions = obj2.get("actions")
        notes = obj2.get("notes")
        assert isinstance(actions, list)
        assert isinstance(notes, list)

        # Fail-closed: if missing key, do not advertise an action that will be rejected.
        assert "dungeon_enter" not in [str(a) for a in actions]
        assert "blocked:dungeon_enter:requires_key_tier_3" in [str(n) for n in notes]

        d = obj2.get("dungeon")
        assert isinstance(d, dict)
        assert int(d.get("tier") or 0) == int(tier)
        assert bool(d.get("requires_key")) is True
        assert bool(d.get("has_key")) is False
