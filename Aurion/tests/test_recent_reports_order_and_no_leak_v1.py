from __future__ import annotations

import json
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


def _get_tile_explain(*, port: int, player_id: str, x: int, y: int) -> dict:
    st, data, _hdrs = http_json(
        "127.0.0.1",
        port,
        "GET",
        f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
    )
    assert st == 200
    assert isinstance(data, dict)
    return data


def _get_recent_reports_items(data: dict) -> list[dict]:
    hint = data.get("village_state_hint")
    assert isinstance(hint, dict)
    panel = hint.get("village_panel")
    assert isinstance(panel, dict)
    secs = panel.get("sections")
    assert isinstance(secs, list)
    rr = [s for s in secs if isinstance(s, dict) and s.get("kind") == "recent_reports"]
    assert len(rr) == 1
    items = rr[0].get("items")
    assert isinstance(items, list)
    out: list[dict] = [x for x in items if isinstance(x, dict)]
    return out


def _write_report(*, workdir: Path, filename: str, obj: dict) -> None:
    reports_dir = workdir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    p = reports_dir / filename
    p.write_text(json.dumps(obj, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def test_recent_reports_order_deterministic_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="r1")
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data = _get_tile_explain(port=port, player_id="p1", x=0, y=0)

    village_id = str(data.get("village_id") or "")
    assert village_id

    # Create three relevant reports with controlled tick + filename ordering.
    _write_report(
        workdir=wd,
        filename="zz_10.json",
        obj={"schema": "travel_report_v1", "tick": 10, "player_id": "p1", "human_hint": "Travel done"},
    )
    _write_report(
        workdir=wd,
        filename="aa_12.json",
        obj={"schema": "build_start_report_v1", "tick": 12, "village_id": village_id, "human_hint": "Build started"},
    )
    _write_report(
        workdir=wd,
        filename="mm_12.json",
        obj={"schema": "scan_report_v1", "tick": 12, "player_id": "p1", "human_hint": "Scan done"},
    )

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        data2 = _get_tile_explain(port=port, player_id="p1", x=0, y=0)

    items = _get_recent_reports_items(data2)
    assert len(items) >= 3

    # Ordering: tick desc, report_id asc.
    top3 = items[:3]
    ticks = [int(it.get("tick", 0) or 0) for it in top3]
    assert ticks[0] == 12 and ticks[1] == 12 and ticks[2] == 10

    ids = [str(it.get("report_id") or "") for it in top3]
    # Two tick=12 reports should be ordered by report_id asc: aa_12.json then mm_12.json.
    assert ids[0] == "aa_12.json"
    assert ids[1] == "mm_12.json"

    # is_last_result marks newest deterministically.
    assert bool(top3[0].get("is_last_result")) is True


def test_recent_reports_no_leak_other_village_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # Register two players so there are two villages.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="p1", x=0, y=0, client_request_id="r1")
        _register_player(port=port, player_id="p2", x=1, y=0, client_request_id="r2")
    run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d1 = _get_tile_explain(port=port, player_id="p1", x=0, y=0)

    v1 = str(d1.get("village_id") or "")
    assert v1

    # Find p2 village deterministically from SSOT.
    villages_doc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    villages = villages_doc.get("villages")
    assert isinstance(villages, dict)
    v2 = ""
    v2x = 0
    v2y = 0
    for vid, v in villages.items():
        if isinstance(v, dict) and str(v.get("owner_id") or "") == "p2":
            v2 = str(vid)
            v2x = int(v.get("x", 0) or 0)
            v2y = int(v.get("y", 0) or 0)
            break
    assert v2 and v2 != v1

    # Ensure tile_explain can resolve that tile for p2.
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _ = _get_tile_explain(port=port, player_id="p2", x=v2x, y=v2y)

    # Write a report for the OTHER village with higher tick; must not appear for p1 panel.
    _write_report(
        workdir=wd,
        filename="other_village_high_tick.json",
        obj={"schema": "build_finished_report_v1", "tick": 99, "village_id": v2, "human_hint": "Other village finished"},
    )

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d1b = _get_tile_explain(port=port, player_id="p1", x=0, y=0)

    items = _get_recent_reports_items(d1b)
    ids = [str(it.get("report_id") or "") for it in items]
    assert "other_village_high_tick.json" not in ids
