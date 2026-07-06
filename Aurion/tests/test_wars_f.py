from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_war_declare_accept_surrender_happy_path() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        wd = Path(tmpdir) / "wd"
        init_workdir(str(wd), seed=1, season_length_ticks=50)

        # Register 2 players
        write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "A", "village_name": "A1", "x": 0, "y": 0}, client_request_id="r1")
        write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "B", "village_name": "B1", "x": 1, "y": 0}, client_request_id="r2")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        # p1 declares war against p2
        write_command(str(wd), player_id="p1", command_type="WAR_DECLARE", payload={"defender_id": "p2", "goal": "raid_tribute"}, client_request_id="w1")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        wars = _read_json(wd / "wars.json")
        wars_map = wars.get("wars")
        assert isinstance(wars_map, dict)
        assert len(wars_map) == 1
        war_id = next(iter(wars_map.keys()))
        assert wars_map[war_id].get("status") == "declared"

        # p2 accepts
        write_command(str(wd), player_id="p2", command_type="WAR_ACCEPT", payload={"war_id": war_id}, client_request_id="w2")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
        wars = _read_json(wd / "wars.json")
        assert wars["wars"][war_id]["status"] == "active"

        # p2 surrenders -> p1 wins
        write_command(str(wd), player_id="p2", command_type="WAR_SURRENDER", payload={"war_id": war_id}, client_request_id="w3")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
        wars = _read_json(wd / "wars.json")
        assert wars["wars"][war_id]["status"] == "ended"
        assert wars["wars"][war_id]["winner_id"] == "p1"


def test_war_accept_only_defender() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        wd = Path(tmpdir) / "wd"
        init_workdir(str(wd), seed=1, season_length_ticks=50)
        write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "A", "village_name": "A1", "x": 0, "y": 0}, client_request_id="r1")
        write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "B", "village_name": "B1", "x": 1, "y": 0}, client_request_id="r2")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        write_command(str(wd), player_id="p1", command_type="WAR_DECLARE", payload={"defender_id": "p2", "goal": "break_wall"}, client_request_id="w1")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
        wars = _read_json(wd / "wars.json")
        war_id = next(iter((wars.get("wars") or {}).keys()))

        # attacker cannot accept
        write_command(str(wd), player_id="p1", command_type="WAR_ACCEPT", payload={"war_id": war_id}, client_request_id="w2")
        res = run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
        assert isinstance(res, dict)
        # ensure status still declared
        wars2 = _read_json(wd / "wars.json")
        assert wars2["wars"][war_id]["status"] == "declared"
