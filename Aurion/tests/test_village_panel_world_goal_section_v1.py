from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests.test_tile_explain_village_panel_v1 import _get_tile_explain, _register_player


def _contract_path() -> str:
    return str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")


def test_village_panel_world_goal_section_present_and_sorted_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_UI_WORLD_GOAL", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = _contract_path()

    # Register player at (0,0) so they have a village.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="reg_wg_1")
    run_tick(str(wd), contract_path=contract)

    # Seed a deterministic region_control report.
    rdir = wd / "reports"
    rdir.mkdir(exist_ok=True)
    rpath = rdir / "region_control_v1.json"
    doc = {
        "schema": "region_control_v1",
        "tick": 1,
        "overall_winner": "ALPHA",
        "dominance": [
            {"tag": "BETA", "regions": 2},
            {"tag": "ALPHA", "regions": 3},
            {"tag": "OMEGA", "regions": 2},
        ],
    }
    rpath.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)

    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    assert str(panel.get("schema") or "") == "village_panel_v2"

    sections = panel.get("sections")
    assert isinstance(sections, list)

    wsec = None
    for s in sections:
        if isinstance(s, dict) and str(s.get("kind") or "") == "world_goal":
            wsec = s
            break

    assert isinstance(wsec, dict)
    assert str(wsec.get("schema") or "") == "village_panel_world_goal_v1"
    assert str(wsec.get("goal") or "")
    assert str(wsec.get("overall_winner") or "") == "ALPHA"

    top = wsec.get("top_dominance")
    assert isinstance(top, list)
    # Sorted by regions desc, tag asc.
    prev = None
    for it in top:
        assert isinstance(it, dict)
        tag = str(it.get("tag") or "")
        regions = int(it.get("regions") or 0)
        assert tag
        if prev is not None:
            prev_regions, prev_tag = prev
            assert (prev_regions > regions) or (prev_regions == regions and prev_tag <= tag)
        prev = (regions, tag)

    hh = str(wsec.get("human_hint") or "").strip()
    assert hh
