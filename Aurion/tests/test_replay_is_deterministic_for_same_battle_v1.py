from __future__ import annotations

import json

from clients.game_api.service import build_replay_view_v1


def test_replay_is_deterministic_for_same_battle_v1() -> None:
    replay = {
        "battle_id": "b2",
        "tick": 11,
        "attacker": {"tactic": "AGGRESSIVE_PUSH"},
        "defender": {"tactic": "FORTIFY_DELAY"},
        "phases": [
            {"id": "approach", "events": [{"type": "note", "msg": "x"}]},
            {"id": "clash", "events": [{"type": "damage", "side": "defender", "amount": 2}]},
        ],
        "outcome": {"winner": "defender", "reason": "MAX_PHASES", "losses": {"attacker": {"militia": 1}, "defender": {}}, "loot": {}},
    }

    v1 = build_replay_view_v1(replay=replay)
    v2 = build_replay_view_v1(replay=replay)

    b1 = json.dumps(v1, ensure_ascii=False, sort_keys=True).encode("utf-8")
    b2 = json.dumps(v2, ensure_ascii=False, sort_keys=True).encode("utf-8")
    assert b1 == b2
