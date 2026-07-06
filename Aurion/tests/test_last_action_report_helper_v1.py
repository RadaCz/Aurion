"""Unit test for the quick-action last_action_report helper (gameflow feed)."""

import json
from pathlib import Path

from clients.game_api.last_action_report import quick_action_summary, write_quick_action_report


def test_summaries_per_action_type():
    s, h = quick_action_summary("VILLAGE_BUILD_START", {"building": "farm"})
    assert "farm" in s.lower() and h
    assert "První" not in s and "Stavba" not in s
    s, h = quick_action_summary("TRAIN", {"unit": "militia", "count": 5})
    assert "5" in s and "militia" in s
    s, h = quick_action_summary("SCOUT_SEND", {"to_x": 1, "to_y": 0})
    assert "(1,0)" in s
    s, h = quick_action_summary("ATTACK", {})
    assert "Raid" in s or "raid" in s.lower()
    assert "Nájezd" not in s
    assert s and h
    # unknown type still yields a non-empty summary + hint (never blank)
    s, h = quick_action_summary("WHATEVER", {})
    assert s and h


def test_write_produces_valid_report(tmp_path: Path):
    write_quick_action_report(
        workdir=str(tmp_path), player_id="player1", cmd_type="VILLAGE_BUILD_START",
        payload={"building": "lumberyard"}, tick=7, filename_fn=lambda pid: f"{pid}_last_action.json",
    )
    p = tmp_path / "reports" / "player1_last_action.json"
    assert p.exists()
    doc = json.loads(p.read_text(encoding="utf-8"))
    assert doc["schema"] == "last_action_report_v1"
    assert doc["ok"] is True and doc["status"] == "ok"
    assert doc["lifecycle"] == "accepted"
    assert doc["action_type"] == "VILLAGE_BUILD_START"
    assert doc["tick"] == 7
    assert "lumberyard" in doc["summary"].lower() and doc["next_hint"]


def test_train_report_records_requested_count(tmp_path: Path):
    # P0.8 transparency: the accepted report records the REQUESTED count; the truthful completed
    # count (or rejection) is surfaced by status.player_feed, since training is all-or-nothing.
    write_quick_action_report(
        workdir=str(tmp_path), player_id="p2", cmd_type="TRAIN",
        payload={"unit": "militia", "count": 5}, tick=3, filename_fn=lambda pid: f"{pid}_last_action.json",
    )
    doc = json.loads((tmp_path / "reports" / "p2_last_action.json").read_text(encoding="utf-8"))
    assert doc["lifecycle"] == "accepted"
    assert doc["requested_count"] == 5
    assert "5" in doc["summary"] and "militia" in doc["summary"]
