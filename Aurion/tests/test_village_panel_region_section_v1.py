from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests.test_tile_explain_village_panel_v1 import _get_tile_explain, _register_player


def _contract_path() -> str:
    return str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")


def test_village_panel_region_section_present_and_sorted_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_UI_VILLAGE_PANEL_REGION", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = _contract_path()

    # Register player at (0,0) so they have a village.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="reg_region_1")
    run_tick(str(wd), contract_path=contract)

    # Seed additional villages into villages.json to create multiple regions and non-trivial scores.
    vpath = wd / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    assert isinstance(vdoc, dict)
    vmap = vdoc.get("villages")
    assert isinstance(vmap, dict)

    # Ensure deterministic ids and values.
    vmap["v_npc_a"] = {
        "village_id": "v_npc_a",
        "owner_id": "npc",
        "x": 12,
        "y": 0,
        "resources": {"wood": 200, "clay": 200, "iron": 200, "food": 200},
        "troops": {"militia": 3},
    }
    vmap["v_npc_b"] = {
        "village_id": "v_npc_b",
        "owner_id": "npc",
        "x": 25,
        "y": 0,
        "resources": {"wood": 50, "clay": 50, "iron": 50, "food": 50},
        "troops": {"militia": 1},
    }
    vpath.write_text(json.dumps(vdoc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)

    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    assert str(panel.get("schema") or "") == "village_panel_v2"

    sections = panel.get("sections")
    assert isinstance(sections, list)

    rsec = None
    for s in sections:
        if isinstance(s, dict) and str(s.get("kind") or "") == "region":
            rsec = s
            break

    assert isinstance(rsec, dict)
    assert str(rsec.get("schema") or "") == "village_panel_region_v1"
    assert str(rsec.get("region_id") or "")
    assert isinstance(rsec.get("your_score"), int)

    top = rsec.get("top_regions")
    assert isinstance(top, list)
    # Top is sorted by score desc then region_id asc.
    prev = None
    for it in top:
        assert isinstance(it, dict)
        rid = str(it.get("region_id") or "")
        sc = int(it.get("score") or 0)
        assert rid
        if prev is not None:
            prev_sc, prev_rid = prev
            assert (prev_sc > sc) or (prev_sc == sc and prev_rid <= rid)
        prev = (sc, rid)

    hh = str(rsec.get("human_hint") or "").strip()
    assert hh
