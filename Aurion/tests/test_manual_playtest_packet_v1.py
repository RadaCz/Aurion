from __future__ import annotations

import json
from pathlib import Path

from tools.manual_playtest_packet_v1 import build_packet, write_packet


def test_manual_playtest_packet_writes_artifacts_v1(tmp_path: Path) -> None:
    packet = write_packet(report_dir=tmp_path / "manual")

    assert packet["schema"] == "manual_playtest_packet_v1"
    assert packet["ok"] is True
    assert packet["verdict"] == "MANUAL_PLAYTEST_PACKET_READY"
    assert (tmp_path / "manual" / "manual_playtest_packet.json").exists()
    assert (tmp_path / "manual" / "manual_playtest_notes.md").exists()
    assert (tmp_path / "manual" / "manual_playtest_notes.html").exists()
    assert (tmp_path / "manual" / "manual_playtest_answers_template.json").exists()

    raw = json.loads((tmp_path / "manual" / "manual_playtest_packet.json").read_text(encoding="utf-8"))
    question_ids = {q["id"] for q in raw["questions"]}
    assert "first_thing_seen" in question_ids
    assert "next_goal_visible" in question_ids
    assert "report_replay_found" in question_ids
    assert "lost_motivation" in question_ids


def test_manual_playtest_packet_has_triage_and_no_state_side_effects_v1() -> None:
    packet = build_packet()
    assert set(packet["triage_rule"].keys()) == {"P0", "P1", "P2"}
    assert packet["determinism"]["wall_clock_used_for_truth"] is False
    assert packet["determinism"]["network"] == "none"
    assert packet["determinism"]["direct_core_state_mutation"] is False
    assert len(packet["questions"]) == 13
    assert packet["answers_template"] == "manual_playtest_answers_template.json"
    assert "human_playtest_triage_v1" in packet["triage_tool"]
