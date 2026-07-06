from __future__ import annotations

import json
from pathlib import Path

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir


def _set_player_xy(wd: Path, player_id: str, x: int, y: int) -> None:
    p = wd / "players.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    pm = doc.get("players")
    assert isinstance(pm, dict) and player_id in pm
    rec = pm[player_id]
    assert isinstance(rec, dict)
    rec["x"] = int(x)
    rec["y"] = int(y)
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def test_tile_explain_village_panel_has_v2_schema_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    # At-tile: village panel present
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
        assert panel.get("schema") == "village_panel_v2"
        assert isinstance(panel.get("sections"), list)

    # Off-tile + not scanned: fail-closed (no village_state_hint)
    seed_demo(str(wd))  # deterministic overwrite back to canonical baseline
    _set_player_xy(wd, "tg_1", 5, 5)
    with start_game_api_server(workdir=str(wd)) as (_httpd2, port2):
        st2, obj2, _hdrs2 = http_json(
            "127.0.0.1",
            port2,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st2 == 200
        assert isinstance(obj2, dict) and bool(obj2.get("ok"))
        vh = obj2.get("village_state_hint")
        if vh is None:
            assert ("village_state_hint" not in obj2) or (obj2.get("village_state_hint") is None)
        else:
            assert isinstance(vh, dict)
            assert "village_panel" not in vh
