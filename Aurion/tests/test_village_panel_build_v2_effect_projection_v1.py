from __future__ import annotations

import json
from pathlib import Path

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


def test_village_panel_build_v2_includes_effect_projection_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    seed_demo(str(wd))

    contract = str(wd / "contract.json")
    (wd / "contract.json").write_text("{}", encoding="utf-8")

    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)

    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    sections = panel.get("sections")
    assert isinstance(sections, list)

    build_sec = None
    for s in sections:
        if isinstance(s, dict) and s.get("kind") == "build":
            build_sec = s
            break
    assert isinstance(build_sec, dict)
    assert build_sec.get("schema") == "village_panel_build_v2"

    options = build_sec.get("options")
    assert isinstance(options, list)
    assert len(options) > 0
    # Any option must include deterministic projected_effects surface.
    one = None
    for o in options:
        if isinstance(o, dict) and isinstance(o.get("projected_effects"), dict):
            one = o
            break
    assert isinstance(one, dict)
    pe = one.get("projected_effects")
    assert isinstance(pe, dict)
    caps_delta = pe.get("caps_delta")
    assert isinstance(caps_delta, dict)
    for k in ["wood", "clay", "iron", "food"]:
        assert k in caps_delta
        assert isinstance(caps_delta.get(k), int)
