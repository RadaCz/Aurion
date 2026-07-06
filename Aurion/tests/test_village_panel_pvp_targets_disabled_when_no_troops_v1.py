from __future__ import annotations

import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_village_panel_pvp_targets_disabled_when_no_troops_v1(tmp_path: Path, monkeypatch) -> None:
    """Village panel PvP: show deterministic nearby targets even if no troops; targets must be disabled."""
    monkeypatch.setenv("AURION_UI_VILLAGE_PANEL_PVP", "1")
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    seed_demo(str(wd))

    # Load player's village coordinates and ensure no troops.
    vpath = wd / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    vx = 0
    vy = 0
    if isinstance(vdoc.get("villages"), dict) and isinstance(vdoc["villages"].get("v_001"), dict):
        vv = vdoc["villages"]["v_001"]
        try:
            vx = int(vv.get("x") or 0)
            vy = int(vv.get("y") or 0)
        except (OSError, ValueError, TypeError):
            vx, vy = 0, 0
        vv["troops"] = {}
    vpath.write_text(json.dumps(vdoc, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")

    # Place player on their own village tile.
    ppath = wd / "players.json"
    pdoc = json.loads(ppath.read_text(encoding="utf-8"))
    pdoc["players"]["tg_1"]["x"] = int(vx)
    pdoc["players"]["tg_1"]["y"] = int(vy)
    ppath.write_text(json.dumps(pdoc, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/map/tile_explain?player_id=tg_1&x={int(vx)}&y={int(vy)}",
        )
        assert st == 200
        assert isinstance(obj, dict) and bool(obj.get("ok"))
        vsh = obj.get("village_state_hint")
        assert isinstance(vsh, dict)
        vp = vsh.get("village_panel")
        assert isinstance(vp, dict)
        assert vp.get("schema") in {"village_panel_v2", "village_panel_v1"}

        secs = vp.get("sections")
        assert isinstance(secs, list)
        pvp = None
        for s in secs:
            if isinstance(s, dict) and s.get("kind") == "pvp":
                pvp = s
                break
        assert isinstance(pvp, dict)
        assert pvp.get("schema") == "village_panel_pvp_v1"
        assert "no troops" in str(pvp.get("human_hint") or "").lower()

        targets = pvp.get("targets")
        assert isinstance(targets, list)
        # Deterministic top targets may be fewer on tiny demos, but must be stable and disabled.
        assert len(targets) >= 1
        for t in targets:
            assert isinstance(t, dict)
            assert t.get("schema") == "pvp_target_v1"
            assert t.get("can_start") is False
            assert "cta" not in t
