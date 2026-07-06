"""60min autoplayer (v659) — the first-hour loop is alive and never freezes (anti-idle).

Runs a short autoplay (following the SERVER player_flow recommendations) and asserts the core
invariants: the player is never left without an action (idle_steps == 0), and real content happens
(builds + trains + a populated completion feed). Reaching a successful raid depends on early-game
balance (NPC strength vs army) and is the 60min tool's job, not this fast guard.
"""

from pathlib import Path

import pytest

from tools.player_60min_autoplayer_v1 import run_autoplayer

pytestmark = [pytest.mark.gate]


def test_first_hour_loop_is_alive_and_non_idle(tmp_path: Path):
    doc = run_autoplayer(workdir=tmp_path / "auto", max_steps=60)
    m = doc["metrics"]
    # Anti-idle: the server flow must always offer the player an enabled action.
    assert m["idle_steps"] == 0, f"anti-idle violated: {m['idle_steps']} idle steps"
    # Real content within the early window — and the loop CLOSES on combat (first raid reached).
    assert m["time_to_first_build"] is not None, "never built"
    assert m["time_to_first_train"] is not None, "never trained"
    assert m["time_to_first_raid"] is not None, "never reached a first raid (combat loop did not close)"
    assert m["feed_results_count"] > 0, "no completion feed results"
    assert m["actions_executed"] >= 5
    # First HOUR (not just first loop): the player collects rewards and does NOT farm one camp.
    assert m["rewards_claimed"] >= 1, "never claimed a quest reward"
    assert m["raid_count"] <= 10, f"farmed the same camp ({m['raid_count']} raids)"
    # Content DEPTH: the chain advances through several quests + the player grows territory (tiles),
    # not just the first combat loop.
    assert m["quests_advanced"] >= 5, f"chain too shallow ({m['quests_advanced']} quests advanced)"
    assert m["tiles_claimed"] >= 3, f"no territory growth ({m['tiles_claimed']} tiles claimed)"
