from __future__ import annotations

from pathlib import Path


def test_command_submit_is_deterministic(tmp_path: Path) -> None:
    """Same command payload must produce same command_id and same line."""
    from tools.command_submit import submit_command

    wd = tmp_path
    wd.mkdir(parents=True, exist_ok=True)

    cmdA = {"type": "VILLAGE_BUILD_START", "tick": 1, "player": "p1", "payload": {"b": "farm", "x": 1}}
    cmdB = {"player": "p1", "payload": {"x": 1, "b": "farm"}, "tick": 1, "type": "VILLAGE_BUILD_START"}

    r1 = submit_command(workdir=wd, command=cmdA)
    r2 = submit_command(workdir=wd, command=cmdB)

    assert r1.command_id == r2.command_id
    assert r1.line == r2.line

    lines = (wd / "commands.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert lines[0] == lines[1]
