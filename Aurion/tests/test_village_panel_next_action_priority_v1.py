from __future__ import annotations

import base64
import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests.test_tile_explain_village_panel_v1 import _get_tile_explain, _register_player


def _contract_path() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def _decode_payload_b64(s: str) -> dict:
    raw = base64.b64decode(s.encode("ascii"))
    return json.loads(raw.decode("utf-8"))


def _get_next_action(panel: dict) -> dict:
    secs = panel.get("sections")
    assert isinstance(secs, list)
    na = [s for s in secs if isinstance(s, dict) and s.get("kind") == "next_action"]
    assert len(na) == 1
    out = na[0]
    assert str(out.get("schema") or "") == "village_panel_next_action_v1"
    return out


def test_village_panel_next_action_is_build_when_startable_v1(tmp_path, monkeypatch) -> None:
    """When no build is active and there is a startable build option, next_action must be canonical build CTA."""
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_DISABLE_LEGACY_BUILD", "1")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "0")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = _contract_path()

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    assert str(panel.get("schema") or "") == "village_panel_v2"

    na = _get_next_action(panel)
    assert bool(na.get("can_start")) is True
    cta = na.get("cta")
    assert isinstance(cta, dict)
    assert str(cta.get("command_type") or "") == "VILLAGE_BUILD_START"
    pb64 = str(cta.get("payload_b64") or "")
    assert pb64
    payload = _decode_payload_b64(pb64)
    assert str(payload.get("building") or "")
    # Never emit legacy BUILD payloads.
    assert str(cta.get("command_type") or "") != "BUILD"


def test_village_panel_next_action_is_wait_when_build_active_v1(tmp_path, monkeypatch) -> None:
    """When a build is active, next_action must be Wait (fail-closed, no CTA)."""
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_DISABLE_LEGACY_BUILD", "1")
    monkeypatch.setenv("AURION_ALLOW_LEGACY_BUILD", "0")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = _contract_path()

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
    run_tick(str(wd), contract_path=contract)

    # 2026-07-23: entry build costs were scaled up; top up so a build option is startable and
    # actually starts (this test is about the next-action priority when a build is ACTIVE, not
    # about affordability).
    _vd = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    for _v in (_vd.get("villages") or {}).values():
        if isinstance(_v, dict) and _v.get("owner_id") == "tg_1":
            _v["resources"] = {"wood": 800, "clay": 800, "iron": 800, "food": 800}
    (wd / "villages.json").write_text(json.dumps(_vd), encoding="utf-8")

    # Pick one startable build option and start it.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    secs = panel.get("sections")
    assert isinstance(secs, list)
    build_sec = [s for s in secs if isinstance(s, dict) and s.get("kind") == "build"][0]
    opts = build_sec.get("options")
    assert isinstance(opts, list)
    startable = None
    for o in opts:
        if isinstance(o, dict) and bool(o.get("can_start")):
            startable = o
            break
    assert isinstance(startable, dict)
    cta0 = startable.get("cta")
    assert isinstance(cta0, dict)
    pb64 = str(cta0.get("payload_b64") or "")
    assert pb64
    payload = _decode_payload_b64(pb64)
    village_id = str(data.get("village_id") or "")
    assert payload.get("village_id") == village_id
    building = str(payload.get("building") or "")
    assert building

    write_command(str(wd), player_id="tg_1", command_type="VILLAGE_BUILD_START", payload={"village_id": village_id, "building": building}, client_request_id="tx_build_1")
    run_tick(str(wd), contract_path=contract)

    # Now next_action must be Wait, fail-closed.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data2 = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
    hint2 = data2.get("village_state_hint")
    assert isinstance(hint2, dict)
    panel2 = hint2.get("village_panel")
    assert isinstance(panel2, dict)
    na = _get_next_action(panel2)
    assert bool(na.get("can_start")) is False
    assert na.get("cta") is None
    assert str(na.get("title") or "").strip().lower() == "wait"
    assert str(na.get("human_hint") or "").strip()
