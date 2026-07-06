from __future__ import annotations

from pathlib import Path

import pytest

from game.client_writer import WriterError, write_command
from game.mvp.tick_runner import init_workdir


def test_writer_rejects_unknown_command(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1)

    with pytest.raises(WriterError) as ei:
        write_command(
            str(wd),
            player_id="p1",
            command_type="NOT_A_REAL_COMMAND",
            payload={},
            client_request_id="r1",
        )
    assert ei.value.code == "unknown_command"


def test_writer_rejects_invalid_payload(tmp_path: Path) -> None:
    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1)

    # VILLAGE_BUILD_START requires village_id+building
    with pytest.raises(WriterError) as ei:
        write_command(
            str(wd),
            player_id="p1",
            command_type="VILLAGE_BUILD_START",
            payload={"building": "farm"},
            client_request_id="r2",
        )
    assert ei.value.code == "invalid_payload"
