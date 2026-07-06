from __future__ import annotations

import json
from pathlib import Path

from tools.confused_player_bot_v1 import classify_confused_player, run_confused_player


def test_confused_player_bot_passes_current_ui_v1(tmp_path: Path) -> None:
    doc = run_confused_player(report_dir=tmp_path / "reports")

    assert doc["schema"] == "confused_player_bot_v1"
    assert doc["verdict"] == "CONFUSED_PLAYER_CAN_CONTINUE"
    assert doc["confused_player_score"] == 100
    assert doc["failed_steps"] == []
    assert doc["ready_for_human_playtest"] is True


def test_confused_player_bot_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_confused_player(report_dir=tmp_path / "reports")
    json_path = tmp_path / "reports" / "confused_player_bot_v1.json"
    md_path = tmp_path / "reports" / "confused_player_bot_v1.md"
    html_path = tmp_path / "reports" / "confused_player_bot_v1.html"

    assert json_path.exists()
    assert md_path.exists()
    assert html_path.exists()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    assert raw["verdict"] == doc["verdict"]
    assert "Aurion Confused Player Bot" in md_path.read_text(encoding="utf-8")
    assert "Aurion Confused Player Bot" in html_path.read_text(encoding="utf-8")


def test_confused_player_bot_required_surfaces_v1(tmp_path: Path) -> None:
    doc = run_confused_player(report_dir=tmp_path / "reports")
    by_name = {step["name"]: step for step in doc["steps"]}

    for name in (
        "obvious_first_click",
        "first_click_is_player_language",
        "developer_tools_not_primary",
        "first_plan_visible",
        "reward_surface_visible",
        "next_goal_surface_visible",
        "report_proof_path_visible",
        "map_or_village_surface_visible",
        "primary_surface_not_raw_api",
        "human_playtest_handoff_exists",
    ):
        assert by_name[name]["ok"] is True, by_name[name]


def test_confused_player_bot_classification_is_fail_closed_v1() -> None:
    assert classify_confused_player(100, []) == "CONFUSED_PLAYER_CAN_CONTINUE"
    assert classify_confused_player(80, ["reward_surface_visible"], canonical_play=False) == "CONFUSED_PLAYER_NEEDS_P1_POLISH"
    assert classify_confused_player(80, ["obvious_first_click"], canonical_play=False) == "CONFUSED_PLAYER_LOST"
    assert classify_confused_player(60, [], canonical_play=False) == "CONFUSED_PLAYER_LOST"


def test_confused_player_bot_does_not_claim_fun_truth_v1(tmp_path: Path) -> None:
    doc = run_confused_player(report_dir=tmp_path / "reports")
    guardrails = "\n".join(doc["guardrails"]).lower()

    assert "cannot prove fun" in guardrails
    assert doc["determinism"]["network"] == "none"
    assert doc["determinism"]["random"] is False
    assert doc["determinism"]["direct_core_state_mutation"] is False
