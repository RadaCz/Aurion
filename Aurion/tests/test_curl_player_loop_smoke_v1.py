"""Ephemeral-server wrapper for curl_player_loop_smoke_v1."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tools.curl_player_loop_smoke_v1 import run_smoke


@pytest.fixture
def smoke_wd(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_DEV_MODE", "1")
    wd = tmp_path / "gw"
    if wd.exists():
        shutil.rmtree(wd)
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    return wd


@pytest.mark.xdist_group(name="heavy_io")
def test_curl_player_loop_smoke_ephemeral(smoke_wd):
    # tick_wait_s is a per-wait wall-clock BUDGET, not an assertion: under a
    # saturated -n auto run a single dev-tick round trip can exceed 5s on
    # this machine (the tool's own default is 30s). What must happen — build
    # finishes, effects land — is still asserted, just given room to happen.
    with start_game_api_server(workdir=str(smoke_wd)) as (_httpd, port):
        doc = run_smoke(base_url=f"http://127.0.0.1:{port}", use_dev_tick=True, tick_wait_s=20.0)
    assert doc.get("ok") is True, doc.get("steps")
