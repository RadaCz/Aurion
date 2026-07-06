from __future__ import annotations

from pathlib import Path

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


def test_tile_explain_production_breakdown_no_leak_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    # Off-tile (not at the village): must NOT include production.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, data, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=1&y=0",
        )
        assert st == 200
        assert isinstance(data, dict)
        hint = data.get("village_state_hint")
        if isinstance(hint, dict):
            assert "production" not in hint


def test_production_hint_breakdown_sorted_v1(tmp_path, monkeypatch) -> None:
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
        st, data, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        hint = data.get("village_state_hint")
        assert isinstance(hint, dict)
        prod = hint.get("production")
        assert isinstance(prod, dict)
        assert prod.get("schema") == "production_hint_v2"
        bd = prod.get("breakdown")
        assert isinstance(bd, dict)
        mods = bd.get("mods")
        assert isinstance(mods, list)
        keys = []
        for m in mods:
            assert isinstance(m, dict)
            keys.append((str(m.get("kind") or ""), str(m.get("key") or "")))
        assert keys == sorted(keys)


def test_production_breakdown_sums_to_per_tick_v1(tmp_path, monkeypatch) -> None:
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
        st, data, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        hint = data.get("village_state_hint")
        assert isinstance(hint, dict)
        prod = hint.get("production")
        assert isinstance(prod, dict)
        per_tick = prod.get("per_tick")
        assert isinstance(per_tick, dict)
        bd = prod.get("breakdown")
        assert isinstance(bd, dict)
        base = bd.get("base_per_tick")
        assert isinstance(base, dict)
        mods = bd.get("mods")
        assert isinstance(mods, list)

        acc = {k: int(base.get(k) or 0) for k in ("wood", "clay", "iron", "food")}
        for m in mods:
            assert isinstance(m, dict)
            dpt = m.get("delta_per_tick")
            if not isinstance(dpt, dict):
                continue
            for k in ("wood", "clay", "iron", "food"):
                acc[k] += int(dpt.get(k) or 0)
        assert acc == {k: int(per_tick.get(k) or 0) for k in ("wood", "clay", "iron", "food")}


def test_production_breakdown_fail_closed_does_not_break_hint_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    # Force breakdown builder to fail.
    import clients.game_api.service as svc

    def _boom(*_a, **_kw):
        raise TypeError("boom")

    monkeypatch.setattr(svc, "compute_production_breakdown", _boom)

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, data, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        hint = data.get("village_state_hint")
        assert isinstance(hint, dict)
        prod = hint.get("production")
        assert isinstance(prod, dict)
        assert prod.get("schema") == "production_hint_v2"
        assert "breakdown" not in prod


def test_production_breakdown_report_deterministic_when_enabled_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_WRITE_PROD_BREAKDOWN", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd), contract_path=contract)

    def _call() -> None:
        with start_game_api_server(workdir=str(wd)) as (_httpd, port):
            st, _data, _hdrs = http_json(
                "127.0.0.1",
                port,
                "GET",
                "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
            )
            assert st == 200

    _call()
    reports_dir = wd / "reports"
    files = sorted([p for p in reports_dir.iterdir() if p.is_file() and p.name.startswith("production_breakdown_v1_")])
    assert files
    p = files[0]
    t1 = p.read_text(encoding="utf-8")

    # Second call must not change the already written report content.
    _call()
    t2 = p.read_text(encoding="utf-8")
    assert t1 == t2
