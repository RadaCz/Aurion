from __future__ import annotations

from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_tile_explain_world_goal_hint_present_when_enabled_v1(tmp_path: Path, monkeypatch) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    # Ensure region-control computation has alliance tags to work with.
    # Seeded demo has villages owned by: tg_1, tg_2, npc_0.
    (wd / "alliances.json").write_text(
        '{"schema":"alliances_v0","alliances":{},"member_of":{"tg_1":"AAA","tg_2":"BBB","npc_0":"AAA"}}',
        encoding="utf-8",
    )

    monkeypatch.setenv("AURION_UI_WORLD_GOAL_TILE", "1")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))

        hint = obj.get("world_goal_hint")
        assert isinstance(hint, dict)
        assert hint.get("schema") == "tile_world_goal_hint_v1"
        assert hint.get("goal") == "Control regions"
        assert hint.get("overall_winner") == "AAA"
        assert hint.get("your_tag") == "AAA"
        assert int(hint.get("your_rank") or 0) == 1
        assert int(hint.get("your_regions") or 0) == 1

        top = hint.get("top_dominance")
        assert isinstance(top, list)
        assert len(top) >= 1
        assert top[0] == {"tag": "AAA", "regions": 1}
