from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command
from game.mvp.vouchers import redeem_voucher


def test_voucher_redeem_enforces_per_season_caps(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=100)
    contract_path = wd / "contract.json"
    contract_path.write_text("{}", encoding="utf-8")

    write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "P1", "village_name": "V1", "x": 1, "y": 1}, client_request_id="v_reg")
    run_tick(str(wd), contract_path=str(contract_path))

    # Give the player voucher inventory.
    items_path = wd / "items.json"
    # init_workdir may not create items.json until first mint; create it explicitly.
    items = {"schema": "items_v1", "items": {"p1": {"voucher/research_progress_v1": 11}}}
    items_path.write_text(json.dumps(items), encoding="utf-8")

    # The registry default cap for voucher/* is 10 per season.
    for _ in range(10):
        redeem_voucher(str(wd), player_id="p1", voucher_id="voucher/research_progress_v1", amount=1)

    with pytest.raises(AssertionError):
        redeem_voucher(str(wd), player_id="p1", voucher_id="voucher/research_progress_v1", amount=1)
