"""Regression: quick/build must canonicalize farm -> crop_field (village ring slot)."""

from __future__ import annotations

from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    contract = str(wd / "contract.json")
    (wd / "contract.json").write_text('{"schema":"contract_v0","world_seed":"1"}', encoding="utf-8")
    write_command(
        str(wd),
        player_id="p1",
        command_type="REGISTER",
        payload={"nickname": "T", "village_name": "V", "x": 5, "y": 5},
        client_request_id="reg",
    )
    run_tick(str(wd), contract_path=contract)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        yield port, wd, contract


def test_quick_build_farm_writes_crop_field(server):
    port, wd, contract = server
    st, data, _ = http_json(
        "127.0.0.1",
        port,
        "POST",
        "/api/game/quick/build?building=farm&player_id=p1",
        body={"player_id": "p1", "client_request_id": "qb_farm"},
    )
    assert st == 200, data
    for _ in range(8):
        run_tick(str(wd), contract_path=contract)
    st, status, _ = http_json("127.0.0.1", port, "GET", "/api/game/status?player_id=p1")
    assert st == 200, status
    blds = ((status.get("village") or {}).get("buildings") or {})
    assert int(blds.get("crop_field") or 0) >= 1, blds
    assert int(blds.get("farm") or 0) == 0, "farm alias must map to crop_field slot"
