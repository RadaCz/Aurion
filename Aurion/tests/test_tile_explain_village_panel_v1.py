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


def test_tile_explain_owned_village_includes_village_panel_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
        hint = data.get("village_state_hint")
        assert isinstance(hint, dict)
        panel = hint.get("village_panel")
        assert isinstance(panel, dict)
        assert panel.get("schema") in {"village_panel_v1", "village_panel_v2"}
        assert isinstance(panel.get("production"), dict)
        sections = panel.get("sections")
        assert isinstance(sections, list)
        kinds = [s.get("kind") for s in sections if isinstance(s, dict)]
        # Panel is extensible. Enforce canonical prefix + relative order rather than exact equality.
        if panel.get("schema") == "village_panel_v2":
            assert kinds[:1] == ["next_action"], "next_action must be first"
        # Core gameplay sections must exist and preserve relative order.
        for k in ["upgrade", "build", "research", "alchemy"]:
            assert k in kinds
        assert kinds.index("upgrade") < kinds.index("build") < kinds.index("research") < kinds.index("alchemy")


def test_tile_explain_off_tile_does_not_leak_village_panel_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=1, y=0)
        hint = data.get("village_state_hint")
        if isinstance(hint, dict):
            assert "village_panel" not in hint


def test_tile_explain_not_owned_does_not_leak_village_panel_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    # Simulate village owner mismatch (critical no-leak case).
    villages_path = wd / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    vid = [k for k,v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == "tg_1"][0]
    v = vmap[vid]
    assert isinstance(v, dict)
    v["owner_id"] = "someone_else"
    villages_path.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True), encoding="utf-8")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
        hint = data.get("village_state_hint")
        if isinstance(hint, dict):
            assert "village_panel" not in hint


def test_village_panel_options_sorted_and_cta_mapping_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
        panel = (data.get("village_state_hint") or {}).get("village_panel")
        assert isinstance(panel, dict)
        sections = panel.get("sections")
        assert isinstance(sections, list)

        mapping = {
            "upgrade": "VILLAGE_UPGRADE_START",
            "build": "VILLAGE_BUILD_START",
            "research": "RESEARCH_START",
            "alchemy": "ALCHEMY_COMBINE",
        }
        for s in sections:
            assert isinstance(s, dict)
            kind = str(s.get("kind") or "")
            if kind == "next_action":
                # Player-facing projection section. It must be fail-closed.
                assert s.get("schema") == "village_panel_next_action_v1"
                can_start = bool(s.get("can_start"))
                cta = s.get("cta")
                if not can_start:
                    assert cta is None
                continue
            if kind == "recent_reports":
                # Pure projection: no options/cta contract here.
                assert s.get("schema") == "village_panel_recent_reports_v1"
                items = s.get("items")
                assert isinstance(items, list)
                continue
            assert kind in mapping
            opts = s.get("options")
            assert isinstance(opts, list)
            keys = [str(o.get("key") or "") for o in opts if isinstance(o, dict)]
            assert keys == sorted(keys)
            # Verify CTA mapping for a sample option (if any).
            if len(opts) > 0:
                o0 = opts[0]
                assert isinstance(o0, dict)
                cta = o0.get("cta")
                assert isinstance(cta, dict)
                assert cta.get("command_type") == mapping[kind]


def test_village_panel_reasons_exist_in_catalog_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    repo_root = Path(__file__).parent.parent
    reasons_path = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
    obj = json.loads(reasons_path.read_text(encoding="utf-8"))
    catalog = obj.get("reasons") if isinstance(obj, dict) else None
    assert isinstance(catalog, dict)
    known = set([k for k in catalog.keys() if isinstance(k, str)])

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
        panel = (data.get("village_state_hint") or {}).get("village_panel")
        assert isinstance(panel, dict)
        for s in panel.get("sections") or []:
            if not isinstance(s, dict):
                continue
            for o in s.get("options") or []:
                if not isinstance(o, dict):
                    continue
                rs = o.get("reasons")
                assert isinstance(rs, list)
                assert rs == sorted(rs)
                for r in rs:
                    assert isinstance(r, str)
                    assert r in known


def test_village_panel_fail_closed_when_section_builder_throws_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    # Patch a section builder to fail-closed.
    import clients.game_api.service as svc

    def _boom(**_kwargs):
        raise svc.VillagePanelSectionError("boom")

    monkeypatch.setattr(svc, "build_village_panel_section_research_v1", _boom)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="tg_1", x=0, y=0)
        panel = (data.get("village_state_hint") or {}).get("village_panel")
        assert isinstance(panel, dict)
        kinds = [s.get("kind") for s in (panel.get("sections") or []) if isinstance(s, dict)]
        assert "upgrade" in kinds
        assert "alchemy" in kinds
        assert "research" not in kinds


def test_village_panel_eta_remaining_ticks_correct_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    # Inject an active upgrade state with known ticks.
    world_path = wd / "world.json"
    world = json.loads(world_path.read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)

    villages_path = wd / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    vid = [k for k,v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == "tg_1"][0]
    v = vmap[vid]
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
        panel = (data.get("village_state_hint") or {}).get("village_panel")
        assert isinstance(panel, dict)
        sections = panel.get("sections")
        assert isinstance(sections, list)
        up = [s for s in sections if isinstance(s, dict) and s.get("kind") == "upgrade"][0]
        active = up.get("active")
        assert isinstance(active, dict)
        assert active.get("finish_tick") == int(tick) + 7
        assert active.get("remaining_ticks") == 7



def test_village_panel_invariant_breaker_finish_before_start_is_fail_fast_v1() -> None:
    import clients.game_api.service as svc

    # Minimal reasons catalog: accept known keys.
    repo_root = Path(__file__).parent.parent
    reasons_path = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
    obj = json.loads(reasons_path.read_text(encoding="utf-8"))
    reasons = obj.get("reasons") if isinstance(obj, dict) else None
    assert isinstance(reasons, dict)
    catalog = {str(k): "" for k in reasons.keys() if isinstance(k, str)}

    with pytest.raises(svc.VillagePanelContractError):
        svc.build_village_panel_section_upgrade_v1(
            tick=100,
            village_id="v1",
            village={
                "upgrade": {
                    "active": True,
                    "building_id": "hq",
                    "start_tick": 20,
                    "finish_tick": 10,
                    "tx_id": "tx_bad",
                }
            },
            village_state_hint={},
            village_upgrade_options={"schema": "village_upgrade_options_v1", "options": []},
            reasons_catalog=catalog,
        )
