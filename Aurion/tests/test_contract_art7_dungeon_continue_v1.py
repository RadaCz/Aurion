"""CONTRACT art. 7 — a won dungeon room must lead somewhere (iter-5 G1).

The engine runs a 3-room dungeon and drops hero gear only at the full
CLEAR (dungeon_raid.py -> resolve_hero_gear_drop -> inventory.json; the
multi-room clear itself is pinned by
test_dungeon_reward_mints_hero_gear_with_rarity_v1). But the client had
no path there: /api/game/dungeons/recent silently skipped ACTIVE runs,
so after winning room 1 the player saw only a bare "(x,y)!" toast and
the gear chain (contract art. 7: key -> dungeon -> gear -> equip ->
stronger resolve) was unreachable by clicking.

Pins:
- dungeons/recent projects ACTIVE runs (with a resolved room) including
  a "status" field; an ACTIVE run with no battle yet stays hidden.
- world.js pollRaidResult branches on status: ACTIVE win -> continue
  CTA (openDungeonRaidModal), CLEARED -> honest gear message, FAILED ->
  honest defeat; copy via i18n keys present in EN (SSOT) and CS.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests._helpers.http_client import http_json

REPO = Path(__file__).resolve().parents[1]


@pytest.mark.slow_io
def test_dungeons_recent_includes_active_run_v1(tmp_path: Path, start_game_api_server):
    wd = tmp_path
    (wd / "world.json").write_text(
        json.dumps({"schema": "world_v0", "tick": 100, "seed": 1}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (wd / "players.json").write_text(
        json.dumps({"schema": "players_v0", "players": {"p1": {"id": "p1"}}}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    runs = {
        "schema": "dungeon_runs_v1",
        "runs": {
            # Room 1 won, run waiting on room 2 — MUST be visible.
            "run_active": {
                "run_id": "run_active", "player_id": "p1", "poi_id": "dng_6_0",
                "x": 6, "y": 0, "tier": 1, "room": 2, "status": "ACTIVE",
                "started_tick": 90, "ended_tick": None,
                "event_id": "battle_r1", "winner": "attacker", "outcome": "win",
            },
            # Freshly created, no battle yet — stays hidden (nothing to show).
            "run_untouched": {
                "run_id": "run_untouched", "player_id": "p1", "poi_id": "dng_9_9",
                "x": 9, "y": 9, "tier": 1, "room": 1, "status": "ACTIVE",
                "started_tick": 99,
            },
            "run_done": {
                "run_id": "run_done", "player_id": "p1", "poi_id": "dng_5_5",
                "x": 5, "y": 5, "tier": 2, "room": 3, "status": "CLEARED",
                "started_tick": 80, "ended_tick": 85,
                "event_id": "battle_done", "winner": "attacker", "outcome": "win",
            },
        },
    }
    (wd / "dungeon_runs.json").write_text(json.dumps(runs, sort_keys=True) + "\n", encoding="utf-8")

    httpd, port = start_game_api_server(wd)
    try:
        st, data, _hdrs = http_json(
            "127.0.0.1", port, "GET",
            "/api/game/dungeons/recent?player_id=p1&limit=10", timeout_seconds=3,
        )
        assert st == 200 and data.get("ok") is True
        by_id = {it["run_id"]: it for it in data["items"]}
        assert "run_active" in by_id, (
            "CONTRACT art.7 FAIL: mid-run (room won, ACTIVE) is invisible to "
            "the client — it can never offer 'continue to room N', so the "
            "3-room CLEAR and its gear drop are unreachable (iter-5 G1)."
        )
        act = by_id["run_active"]
        assert act.get("status") == "ACTIVE"
        assert int(act.get("dungeon_room")) == 2
        assert "run_untouched" not in by_id, (
            "an ACTIVE run with no battle yet has nothing to show — leaking it "
            "would toast a result for a fight that never happened (std. 4 honesty)"
        )
        assert by_id["run_done"].get("status") == "CLEARED"
    finally:
        httpd.shutdown()
        if hasattr(httpd, "server_close"):
            httpd.server_close()


def test_poll_raid_result_offers_continue_and_honest_endings_v1():
    src = (REPO / "aurion_web" / "js" / "world.js").read_text(encoding="utf-8")
    m = re.search(r"async function pollRaidResult\([\s\S]*?\n\}", src)
    assert m, "pollRaidResult missing from world.js"
    body = m.group(0)
    assert 'data-testid="dungeon-continue-room"' in body and "openDungeonRaidModal(" in body, (
        "CONTRACT art.7 FAIL: a won room must offer a primary 'continue to "
        "room N' CTA that re-opens the dungeon raid modal (engine resumes "
        "the ACTIVE run at the current room)."
    )
    assert 'st==="ACTIVE"' in body or 'status||""' in body, "result must branch on run status"
    assert 't("dungeon.clearedLoot")' in body, (
        "CLEARED must say honestly that loot+gear landed in the inventory, "
        "not a bare '(x,y)!' toast (criterion D)."
    )
    assert 't("dungeon.failedRetry")' in body, (
        "FAILED must state the honest cost of retrying (another key)."
    )


def test_dungeon_continue_i18n_keys_present_v1():
    keys = (
        "dungeon.roomWonTitle", "dungeon.roomWonLead", "dungeon.continueRoom",
        "dungeon.leaveRun", "dungeon.clearedLoot", "dungeon.failedRetry",
    )
    for fname in ("en.js", "cs.js"):
        src = (REPO / "aurion_web" / "i18n" / fname).read_text(encoding="utf-8")
        missing = [k for k in keys if f'"{k}"' not in src]
        assert not missing, f"i18n {fname} missing keys: {missing}"
