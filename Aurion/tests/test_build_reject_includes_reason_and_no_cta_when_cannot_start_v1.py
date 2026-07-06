from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests.test_tile_explain_village_panel_v1 import _get_tile_explain, _register_player


def _set_player_resources_high(*, wd: Path, owner_id: str, value: int = 999999) -> str:
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages")
    assert isinstance(villages, dict)
    vid = ""
    for k, v in villages.items():
        if isinstance(v, dict) and v.get("owner_id") == owner_id:
            vid = str(k)
            break
    assert vid
    v = villages[vid]
    assert isinstance(v, dict)
    v["resources"] = {"wood": value, "clay": value, "iron": value, "food": value}
    (wd / "villages.json").write_text(json.dumps(villages_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return vid


def test_build_reject_includes_reason_and_no_cta_when_cannot_start_v1(tmp_path: Path) -> None:
    """Product contract: when build cannot start (busy), UI must receive hint and cta must be null (fail-closed)."""
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="reg_1")
    run_tick(str(wd), contract_path=contract)

    village_id = _set_player_resources_high(wd=wd, owner_id="p1")

    # Start an active build so subsequent options become busy.
    write_command(
        str(wd),
        player_id="p1",
        command_type="VILLAGE_BUILD_START",
        payload={"village_id": village_id, "building": "warehouse"},
        client_request_id="tx_active_1",
    )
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

    blocked = [o for o in opts if isinstance(o, dict) and (not bool(o.get("can_start")))]
    assert len(blocked) > 0
    for o in blocked:
        assert o.get("cta") is None
        hh = o.get("human_hint")
        assert isinstance(hh, str) and str(hh or "").strip()
