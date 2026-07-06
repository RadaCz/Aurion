import json
from pathlib import Path

import pytest

from game.client_writer import ensure_player_and_village


def _write_json(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8")


def test_start_ensure_is_idempotent(tmp_path: Path):
    # Minimal MVP workdir skeleton
    workdir = tmp_path
    _write_json(
        workdir / "world.json",
        {
            "schema": "world_v0",
            "tick": 0,
            "seed": 1,
            "season": {"season_id": "S1", "length_ticks": 30},
            "params": {"resource_rate_per_tick": 5, "resource_cap": 500, "travel_time_ticks": 3},
            "cursors": {"commands_cursor": 0, "events_cursor": 0},
        },
    )
    _write_json(workdir / "players.json", {"schema": "players_v0", "players": {}})
    _write_json(workdir / "villages.json", {"schema": "villages_v0", "villages": {}})
    (workdir / "commands.jsonl").write_text("", encoding="utf-8")
    (workdir / "events.jsonl").write_text("", encoding="utf-8")
    (workdir / "reports").mkdir()

    pid = "tg_123"
    r1 = ensure_player_and_village(str(workdir), pid, village_name="Alpha", client_request_id="r1")
    assert r1.get("queued") is True

    # Second start (different request id) must not queue a second FOUND_VILLAGE
    r2 = ensure_player_and_village(str(workdir), pid, village_name="Alpha", client_request_id="r2")
    assert r2.get("queued") is True
    assert r2.get("reason") in ("found_village_already_queued", "village_exists")

    lines = [ln for ln in (workdir / "commands.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    found = [json.loads(ln) for ln in lines if json.loads(ln).get("type") == "FOUND_VILLAGE" and json.loads(ln).get("player_id") == pid]
    assert len(found) == 1
