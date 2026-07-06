from __future__ import annotations

import json
from urllib import request

import pytest
pytestmark = [pytest.mark.slow_io]

def _get_json(url: str) -> dict:
    req = request.Request(url, method="GET")
    with request.urlopen(req, timeout=5) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}

def test_tutorial_returns_register_step_for_fresh_world(tmp_path):
    from game.mvp.tick_runner import init_workdir
    from tools.enable_vertical_slice_v1 import enable_vs1
    from clients.game_api.service import _start_test_server

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    enable_vs1(str(wd))

    httpd, port = _start_test_server(str(wd))
    try:
        out = _get_json(f"http://127.0.0.1:{port}/api/game/tutorial?player_id=p1")
        assert out.get("schema") == "tutorial_v1"
        step = out.get("step") or {}
        assert step.get("key") == "register"
    finally:
        httpd.shutdown()
