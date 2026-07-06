from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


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


def test_village_panel_build_queue_preview_deterministic_v1(tmp_path, monkeypatch) -> None:
    """Build section must exist under legacy build gate and be deterministic."""
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")

    def _panel_dump(workdir: Path) -> str:
        contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")
        run_tick(str(workdir), contract_path=contract)
        with start_game_api_server(workdir=str(workdir)) as (_httpd, port):
            data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
        hint = data.get("village_state_hint")
        assert isinstance(hint, dict)
        panel = hint.get("village_panel")
        assert isinstance(panel, dict)
        assert str(panel.get("schema") or "") == "village_panel_v2"
        sections = panel.get("sections")
        assert isinstance(sections, list)
        kinds = [s.get("kind") for s in sections if isinstance(s, dict)]
        assert "build" in kinds
        bsec = [s for s in sections if isinstance(s, dict) and s.get("kind") == "build"][0]
        qp = bsec.get("queue_preview")
        assert isinstance(qp, list)
        # Must be canonical-serializable (no non-JSON types)
        json.dumps(qp, ensure_ascii=False, sort_keys=True)
        # Return stable canonical dump of the section.
        return json.dumps(bsec, ensure_ascii=False, sort_keys=True)

    wd1 = tmp_path / "w1"
    wd2 = tmp_path / "w2"
    wd1.mkdir()
    wd2.mkdir()
    init_workdir(str(wd1), seed=1, season_length_ticks=30)
    init_workdir(str(wd2), seed=1, season_length_ticks=30)
    seed_demo(str(wd1))
    seed_demo(str(wd2))

    d1 = _panel_dump(wd1)
    d2 = _panel_dump(wd2)
    assert d1 == d2
