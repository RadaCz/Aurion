from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tools.postmortem_pack_v1 import write_postmortem


def test_postmortem_written_and_deterministic_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    init_workdir(str(wd), seed=1, season_length_ticks=30)
    (wd / "contract.json").write_text(json.dumps({"schema": "test"}, sort_keys=True) + "\n", encoding="utf-8")

    write_command(
        str(wd),
        player_id="p1",
        command_type="REGISTER",
        payload={"nickname": "P", "village_name": "V", "x": 1, "y": 1},
        client_request_id="t_register",
    )
    run_tick(str(wd), contract_path=str(wd / "contract.json"))
    run_tick(str(wd), contract_path=str(wd / "contract.json"))

    p1 = write_postmortem(str(wd), run_kind="test")
    p2 = write_postmortem(str(wd), run_kind="test")
    assert p1.is_file()
    assert p2.is_file()
    assert p1.read_text(encoding="utf-8") == p2.read_text(encoding="utf-8")
