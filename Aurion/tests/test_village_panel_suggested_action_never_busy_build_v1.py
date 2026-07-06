from __future__ import annotations

import base64
import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests.test_tile_explain_village_panel_v1 import _get_tile_explain, _register_player


def _contract_path() -> str:
    return str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")


def _decode_payload_b64(s: str) -> dict:
    raw = base64.b64decode(s.encode("ascii"))
    obj = json.loads(raw.decode("utf-8"))
    assert isinstance(obj, dict)
    return obj


def test_village_panel_suggested_action_never_busy_build_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_DISABLE_LEGACY_BUILD", "0")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = _contract_path()

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
    run_tick(str(wd), contract_path=contract)

    # Start a build to force busy state
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    sections = panel.get("sections")
    assert isinstance(sections, list)
    build_sec = [s for s in sections if isinstance(s, dict) and s.get("kind") == "build"][0]
    opts = build_sec.get("options")
    assert isinstance(opts, list)

    startable = None
    for o in opts:
        if isinstance(o, dict) and bool(o.get("can_start")):
            startable = o
            break
    assert isinstance(startable, dict)
    cta = startable.get("cta")
    assert isinstance(cta, dict)
    pb64 = cta.get("payload_b64")
    assert isinstance(pb64, str) and pb64
    payload = _decode_payload_b64(pb64)

    village_id = str(data.get("village_id") or "")
    building = str(payload.get("building") or "")
    write_command(str(wd), player_id="tg_1", command_type="VILLAGE_BUILD_START", payload={"village_id": village_id, "building": building}, client_request_id="t_build_1")
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data2 = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint2 = data2.get("village_state_hint")
    assert isinstance(hint2, dict)
    panel2 = hint2.get("village_panel")
    assert isinstance(panel2, dict)

    sugg = panel2.get("suggested_action")
    if sugg is None:
        return
    assert isinstance(sugg, dict)
    assert str(sugg.get("kind") or "") != "build"
