from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.mvp.questline_v1 import compute_quest_progress


def test_quest_chain_completes_in_15min_playtest_v1() -> None:
    """Questline is computed from logs; this test builds a minimal log set."""
    with tempfile.TemporaryDirectory() as td:
        pid = "p1"
        # minimal required files for workdir shape
        Path(td, "commands.jsonl").write_text(
            "\n".join(
                [
                    json.dumps({"schema": "command_v0", "tick": 0, "player_id": pid, "type": "SCOUT_SEND", "payload": {}}),
                    json.dumps({"schema": "command_v0", "tick": 1, "player_id": pid, "type": "BUILD", "payload": {}}),
                    json.dumps({"schema": "command_v0", "tick": 2, "player_id": pid, "type": "ATTACK", "payload": {"to_village_id": "npc_village_1"}}),
                    json.dumps({"schema": "command_v0", "tick": 3, "player_id": pid, "type": "ATTACK", "payload": {"to_village_id": "village_2"}}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        Path(td, "trade_events.jsonl").write_text(json.dumps({"schema": "trade_event_v0", "tick": 4, "player_id": pid, "type": "MARKET_OPEN"}) + "\n", encoding="utf-8")
        (Path(td) / "reports").mkdir(parents=True, exist_ok=True)
        Path(td, "reports", "r_build_finish.json").write_text(json.dumps({"schema": "report_v0", "type": "BUILD_FINISH"}, sort_keys=True) + "\n", encoding="utf-8")
        # PvP closure: battle_report_v1 is the SSOT for attack_player.
        Path(td, "reports", "battle_ev1.json").write_text(
            json.dumps(
                {
                    "schema": "battle_report_v1",
                    "attacker_id": pid,
                    "from": "village_1",
                    "to": "village_2",
                    "winner": "ATTACKER",
                    "loot": {"wood": 1},
                },
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )

        qp = compute_quest_progress(td, pid)
        assert qp.get("all_done") is True
