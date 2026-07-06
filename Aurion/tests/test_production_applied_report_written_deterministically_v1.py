from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _register_player(*, workdir: Path, port: int, player_id: str, x: int, y: int, client_request_id: str) -> None:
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


def _read_report_bytes_sorted(reports_dir: Path) -> list[tuple[str, bytes]]:
    out: list[tuple[str, bytes]] = []
    for p in sorted(reports_dir.glob("production_applied_v1_tick_*_village_*.json")):
        out.append((p.name, p.read_bytes()))
    return out


def test_production_applied_report_written_deterministically_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    contract = str(Path(__file__).parent.parent / "game" / "contracts" / "game_contract_v0.json")

    wd1 = tmp_path / "w1"
    wd2 = tmp_path / "w2"
    wd1.mkdir()
    wd2.mkdir()

    init_workdir(str(wd1), seed=1, season_length_ticks=30)
    init_workdir(str(wd2), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd1)) as (_httpd, port):
        _register_player(workdir=wd1, port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")
    with start_game_api_server(workdir=str(wd2)) as (_httpd, port):
        _register_player(workdir=wd2, port=port, player_id="tg_1", x=0, y=0, client_request_id="tgmsg_1_1")

    run_tick(str(wd1), contract_path=contract)
    run_tick(str(wd2), contract_path=contract)

    r1 = wd1 / "reports"
    r2 = wd2 / "reports"
    assert r1.exists()
    assert r2.exists()

    b1 = _read_report_bytes_sorted(r1)
    b2 = _read_report_bytes_sorted(r2)
    assert b1, "no production_applied reports were written"
    assert [n for (n, _b) in b1] == [n for (n, _b) in b2]
    assert [bb for (_n, bb) in b1] == [bb for (_n, bb) in b2]

    # sanity: each doc must be valid JSON dict with schema field
    for (_n, bb) in b1:
        doc = json.loads(bb.decode("utf-8"))
        assert isinstance(doc, dict)
        assert doc.get("schema") == "production_applied_v1"
