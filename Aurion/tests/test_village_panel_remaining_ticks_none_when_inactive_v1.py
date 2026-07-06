import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def test_village_panel_remaining_ticks_none_when_inactive_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    # tick 1 baseline (no jobs started)
    run_tick(str(wd), contract_path=str(contract))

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
        secs = panel.get("sections")
        assert isinstance(secs, list)

        for sec in secs:
            if not isinstance(sec, dict):
                continue
            # v415+ adds new sections (next_action/recent_reports) that do not expose an "active" job.
            kind = str(sec.get("kind") or "")
            if kind not in {"upgrade", "build", "research", "alchemy"}:
                continue
            active = sec.get("active")
            assert isinstance(active, dict)
            is_active = bool(active.get("active"))
            if is_active:
                # This test expects an idle village; if any section is active, it is a regression.
                raise AssertionError("unexpected_active_job")
            assert active.get("remaining_ticks") is None
