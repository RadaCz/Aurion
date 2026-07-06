from __future__ import annotations

from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests.test_tile_explain_village_panel_v1 import _get_tile_explain, _register_player


def test_build_option_includes_cost_and_effects_shape_v1(tmp_path: Path) -> None:
    """Product contract: every build option exposes cost keys + projected_effects shape for UI."""
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="reg_1")
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)

    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    sections = panel.get("sections")
    assert isinstance(sections, list)
    build_sec = [s for s in sections if isinstance(s, dict) and s.get("kind") == "build"][0]
    opts = build_sec.get("options")
    assert isinstance(opts, list) and len(opts) > 0

    for o in opts:
        assert isinstance(o, dict)
        cost = o.get("cost")
        assert isinstance(cost, dict)
        for rk in ("wood", "clay", "iron", "food"):
            assert rk in cost
            assert int(cost.get(rk) or 0) >= 0

        pe = o.get("projected_effects")
        assert isinstance(pe, dict)
        caps = pe.get("caps_delta")
        assert isinstance(caps, dict)
        for rk in ("wood", "clay", "iron", "food"):
            assert rk in caps
