from __future__ import annotations

import pytest

pytestmark = [pytest.mark.slow_io]

from tests._helpers.http_client import http_json

def test_vertical_slice_blocks_dao_when_hidden(tmp_path) -> None:
    from clients.game_api.service import _start_test_server
    from game.mvp.tick_runner import init_workdir
    from tools.enable_vertical_slice_v1 import enable_vs1

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    enable_vs1(str(wd))

    httpd, port = _start_test_server(str(wd))
    try:
        st, data, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/dao/propose",
            body={"player_id": "p1", "client_request_id": "x1", "payload": {}},
        )
        assert st == 403
        assert data.get("error") == "disabled_by_vertical_slice"
        assert data.get("surface") == "dao"
    finally:
        httpd.shutdown()
        httpd.server_close()
