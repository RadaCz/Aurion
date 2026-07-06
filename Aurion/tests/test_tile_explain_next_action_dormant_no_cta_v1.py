from __future__ import annotations

from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _set_player_state(workdir: str, player_id: str, x: int, y: int, status: str) -> None:
    import json

    p = Path(workdir) / "players.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc.setdefault("players", {})
    ps = doc["players"]
    if not isinstance(ps, dict):
        ps = {}
        doc["players"] = ps
    st = ps.get(player_id)
    if not isinstance(st, dict):
        st = {"name": player_id}
        ps[player_id] = st
    st["x"] = int(x)
    st["y"] = int(y)
    st["status"] = str(status)
    p.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")


def test_tile_explain_next_action_dormant_no_cta_v1(tmp_path: Path, monkeypatch) -> None:
    """Dormant player: next_action must be fail-closed (no CTA) with a human hint."""

    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = str(tmp_path / "w")
    Path(wd).mkdir(parents=True, exist_ok=True)
    init_workdir(wd, seed=1, season_length_ticks=30)
    seed_demo(wd)

    pid = "tg_1"
    # Run one tick to ensure world is initialized, then force DORMANT (projection must fail-closed).
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")
    _set_player_state(wd, pid, 0, 0, status="DORMANT")

    with start_game_api_server(workdir=wd) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            f"/api/game/map/tile_explain?player_id={pid}&x=1&y=0",
        )
        assert st == 200
        na = obj.get("next_action")
        assert isinstance(na, dict)
        assert na.get("schema") == "tile_next_action_v1"
        assert bool(na.get("can_start")) is False
        assert na.get("cta") is None
        hint = str(na.get("human_hint") or "")
        assert hint
        assert "dormant" in hint.lower()
