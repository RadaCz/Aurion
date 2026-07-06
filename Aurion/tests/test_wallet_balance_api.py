from __future__ import annotations

import json

import pytest
pytestmark = [pytest.mark.slow_io]

from game.mvp.ledger import append_entry
from clients.game_api.service import _start_test_server
from game.mvp.tick_runner import init_workdir

from tests._helpers.http_client import http_json

def test_wallet_balance_projection_matches_ledger_api(tmp_path):
    wd = tmp_path / "wd"
    init_workdir(str(wd))
    append_entry(str(wd), {"tx_id": "w1", "tick": 1, "reason": "reward", "amount": {"gold": 5}, "from": "mint", "to": "p1", "category": "reward", "proof_hash": None})
    append_entry(str(wd), {"tx_id": "w2", "tick": 2, "reason": "fee", "amount": {"gold": 2}, "from": "p1", "to": "sink", "category": "fee", "proof_hash": None})

    httpd, port = _start_test_server(str(wd))
    try:
        st, data, _hdrs = http_json("127.0.0.1", port, "GET", "/api/wallet/balance?player_id=p1")
        assert st == 200
        assert data["ok"] is True
        assert int(data["balance"].get("gold", 0)) == 3
    finally:
        httpd.shutdown()
