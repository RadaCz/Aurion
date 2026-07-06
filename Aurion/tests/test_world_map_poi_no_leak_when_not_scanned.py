import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_world_map_dungeon_poi_no_leak_when_seen_not_scanned(tmp_path: Path) -> None:
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    # Register player.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={
                "player_id": "alice",
                "type": "REGISTER",
                "payload": {"nickname": "Alice", "village_name": "A", "x": 0, "y": 0},
                "client_request_id": "reg1",
            },
        )
        assert st == 200
        assert obj.get("status") == "ok"

    run_tick(str(wd), contract_path=contract)

    # Find actual village coords.
    vdoc = json.loads((wd / "villages.json").read_text("utf-8"))
    cx, cy = 0, 0
    for _, vv in (vdoc.get("villages") or {}).items():
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == "alice":
            cx, cy = int(vv.get("x") or 0), int(vv.get("y") or 0)
            break

    # Find a dungeon tile near the village.
    found = None
    for dx in range(-20, 21):
        for dy in range(-20, 21):
            x, y = cx + dx, cy + dy
            t = get_tile(x, y, "1")
            if isinstance(t, dict) and isinstance(t.get("poi"), dict) and str(t["poi"].get("type") or "") == "dungeon":
                found = (x, y)
                break
        if found:
            break
    assert found is not None
    x, y = found
    key = f"{x},{y}"

    # Make tile 'seen' but NOT 'scanned'.
    pdoc = json.loads((wd / "players.json").read_text("utf-8"))
    players = pdoc.setdefault("players", {})
    alice = players.setdefault("alice", {})
    alice["seen_tiles"] = [key]
    alice["scanned_tiles"] = []
    (wd / "players.json").write_text(json.dumps(pdoc, ensure_ascii=False, indent=2, sort_keys=True), "utf-8")

    # Put cooldown into poi_state for that tile.
    ps = {"schema": "poi_state_v1", "items": {key: {"cooldown_until_tick": 999}}}
    (wd / "poi_state.json").write_text(json.dumps(ps, ensure_ascii=False, indent=2, sort_keys=True), "utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st, wm, _hdrs = http_json("127.0.0.1", port2, "GET", "/api/game/world_map?player_id=alice&radius=25")
        assert st == 200
        tiles = wm.get("tiles") or []

        # Locate the dungeon tile in the returned grid.
        got = None
        for row in tiles:
            for t in row:
                if isinstance(t, dict) and int(t.get("x") or 10**9) == x and int(t.get("y") or 10**9) == y:
                    got = t
                    break
            if got:
                break

        assert isinstance(got, dict)
        poi = got.get("poi")
        assert poi == {"type": "dungeon"}
        assert "cooldown_until_tick" not in poi
        assert "cooldown_active" not in poi
