from __future__ import annotations

import json
from pathlib import Path

from clients.game_api.service import build_replay_view_v1


def test_replay_payload_has_frames_and_summary_v1(tmp_path: Path) -> None:
    # Minimal synthetic replay payload (shape-compatible).
    replay = {
        "battle_id": "b1",
        "tick": 10,
        "attacker": {"tactic": "AGGRESSIVE_PUSH"},
        "defender": {"tactic": "FORTIFY_DELAY"},
        "phases": [
            {"id": "approach", "events": [{"type": "note", "msg": "start"}]},
            {"id": "clash", "events": [{"type": "damage", "side": "attacker", "amount": 3}]},
        ],
        "outcome": {"winner": "attacker", "reason": "MAX_PHASES", "losses": {"attacker": {}, "defender": {}}, "loot": {"wood": 1}},
    }

    view = build_replay_view_v1(replay=replay)
    assert isinstance(view, dict)
    assert view.get("schema") == "replay_view_v1"
    assert view.get("exists") is True

    summary = view.get("summary")
    assert isinstance(summary, dict)
    assert isinstance(summary.get("winner"), str)
    assert isinstance(summary.get("attacker_tactic_used"), str)
    assert isinstance(summary.get("defender_tactic_used"), str)

    frames = view.get("frames")
    assert isinstance(frames, list)
    assert len(frames) == 2
    assert isinstance(frames[0], dict)
    assert isinstance(frames[0].get("events"), list)
