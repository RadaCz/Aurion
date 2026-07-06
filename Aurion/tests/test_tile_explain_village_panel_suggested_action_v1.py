from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _register_player(*, port: int, player_id: str, x: int, y: int, client_request_id: str) -> None:
    st, _, _hdrs = http_json(
        "127.0.0.1",
        port,
        "POST",
        "/api/game/register",
        body={
            "player_id": player_id,
            "nickname": player_id,
            "village_name": f"V_{player_id}",
            "x": int(x),
            "y": int(y),
            "client_request_id": client_request_id,
        },
    )
    assert st == 202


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


def _force_rich_resources(*, workdir: Path, owner_id: str) -> str:
    villages_path = workdir / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    vid = [k for k, v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == str(owner_id)][0]
    v = vmap.get(vid)
    assert isinstance(v, dict)
    v["resources"] = {"wood": 10_000, "clay": 10_000, "iron": 10_000, "food": 10_000}
    villages_path.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return str(vid)


def test_tile_explain_village_panel_suggested_action_basic_and_deterministic_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)
    _force_rich_resources(workdir=wd, owner_id="tg_1")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d1 = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
        d2 = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)

        panel1 = ((d1.get("village_state_hint") or {}).get("village_panel"))
        panel2 = ((d2.get("village_state_hint") or {}).get("village_panel"))
        assert isinstance(panel1, dict)
        assert isinstance(panel2, dict)
        assert panel1.get("schema") == "village_panel_v2"
        assert panel2.get("schema") == "village_panel_v2"

        s1 = panel1.get("suggested_action")
        s2 = panel2.get("suggested_action")
        assert s1 == s2

        if s1 is None:
            return
        assert isinstance(s1, dict)
        kind = str(s1.get("kind") or "")
        assert kind in {"upgrade", "research", "alchemy"}
        cta = s1.get("cta")
        assert isinstance(cta, dict)
        assert isinstance(cta.get("payload"), dict)
        assert isinstance(cta.get("command_type"), str) and str(cta.get("command_type") or "")

        # Must reference an option with can_start==True and match the CTA.
        sec = [s for s in (panel1.get("sections") or []) if isinstance(s, dict) and s.get("kind") == kind][0]
        active = sec.get("active")
        assert (active is None) or (isinstance(active, dict) and (not bool(active.get("active"))))
        opts = sec.get("options")
        assert isinstance(opts, list)
        key = str(s1.get("key") or "")
        opt = [o for o in opts if isinstance(o, dict) and str(o.get("key") or "") == key][0]
        assert bool(opt.get("can_start")) is True
        o_cta = opt.get("cta")
        assert isinstance(o_cta, dict)
        assert o_cta.get("command_type") == cta.get("command_type")
        assert o_cta.get("payload") == cta.get("payload")


def test_tile_explain_village_panel_suggested_action_no_leak_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
        _register_player(port=port, player_id="tg_2", x=2, y=0, client_request_id="tgmsg_2_1")

    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        off = _get_tile_explain(port=port, player_id="tg_1", x=1, y=0)
        hint = off.get("village_state_hint")
        if isinstance(hint, dict):
            assert "village_panel" not in hint

        other = _get_tile_explain(port=port, player_id="tg_1", x=2, y=0)
        hint2 = other.get("village_state_hint")
        if isinstance(hint2, dict):
            assert "village_panel" not in hint2


def test_village_panel_suggested_action_roundtrip_command_smoke_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    repo_root = Path(__file__).parent.parent
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)
    _force_rich_resources(workdir=wd, owner_id="tg_1")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
        panel = ((data.get("village_state_hint") or {}).get("village_panel"))
        assert isinstance(panel, dict)
        assert panel.get("schema") == "village_panel_v2"
        s = panel.get("suggested_action")
        if s is None:
            pytest.skip("no suggested action available")
        assert isinstance(s, dict)
        cta = s.get("cta")
        assert isinstance(cta, dict)
        cmd_type = str(cta.get("command_type") or "")
        payload = cta.get("payload")
        assert cmd_type
        assert isinstance(payload, dict)

        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "tg_1", "type": cmd_type, "payload": payload, "client_request_id": "tx_suggest_1"},
        )
        assert st == 200
        assert isinstance(obj, dict)
        assert obj.get("status") == "ok"


def test_village_panel_suggested_action_never_on_busy_section_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    repo_root = Path(__file__).parent.parent
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)
    vid = _force_rich_resources(workdir=wd, owner_id="tg_1")

    # Inject an active upgrade job.
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)
    villages_path = wd / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    v = vmap.get(vid)
    assert isinstance(v, dict)
    v["upgrade"] = {
        "active": True,
        "building_id": "hq",
        "from_level": 1,
        "to_level": 2,
        "start_tick": int(tick),
        "finish_tick": int(tick) + 7,
        "tx_id": "tx_demo",
        "job_id": "job_demo",
        "schema": "upgrade_state_v1",
    }
    villages_path.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True), encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
        panel = ((data.get("village_state_hint") or {}).get("village_panel"))
        assert isinstance(panel, dict)
        assert panel.get("schema") == "village_panel_v2"
        s = panel.get("suggested_action")
        if s is None:
            return
        assert isinstance(s, dict)
        assert str(s.get("kind") or "") != "upgrade"
