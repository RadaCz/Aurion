from pathlib import Path

from game.mvp.tick_runner import init_workdir
from game.client_writer import write_command


def test_writer_dedupes_same_client_request_id(tmp_path):
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    r1 = write_command(
        str(wd),
        player_id="alice",
        command_type="EXPEDITION",
        payload={},
        client_request_id="dup_1",
    )
    assert r1["status"] == "ok"

    r2 = write_command(
        str(wd),
        player_id="alice",
        command_type="EXPEDITION",
        payload={},
        client_request_id="dup_1",
    )
    # outcome ledger: retries return the same outcome (idempotent)
    assert r2["status"] == r1["status"]
    assert r2.get("command_id") == r1.get("command_id")

    cmds_p = Path(wd) / "commands.jsonl"
    lines = [ln for ln in cmds_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1
