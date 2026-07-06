from __future__ import annotations

import json
from pathlib import Path

from tools.boredom_proxy_bot_v1 import classify_boredom, run_boredom_proxy


def test_boredom_proxy_bot_passes_current_ui_flow_v1(tmp_path: Path) -> None:
    doc = run_boredom_proxy(workdir=tmp_path / "work", report_dir=tmp_path / "reports")

    assert doc["schema"] == "boredom_proxy_bot_v1"
    assert doc["verdict"] == "BOREDOM_RISK_LOW"
    assert doc["engagement_friction_score"] == 100
    assert doc["failed_steps"] == []


def test_boredom_proxy_bot_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_boredom_proxy(workdir=tmp_path / "work", report_dir=tmp_path / "reports")
    json_path = tmp_path / "reports" / "boredom_proxy_bot_v1.json"
    md_path = tmp_path / "reports" / "boredom_proxy_bot_v1.md"
    html_path = tmp_path / "reports" / "boredom_proxy_bot_v1.html"

    assert json_path.exists()
    assert md_path.exists()
    assert html_path.exists()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    assert raw["verdict"] == doc["verdict"]
    assert "Aurion Boredom Proxy Bot" in md_path.read_text(encoding="utf-8")
    assert "Aurion Boredom Proxy Bot" in html_path.read_text(encoding="utf-8")


def test_boredom_proxy_bot_required_friction_signals_v1(tmp_path: Path) -> None:
    doc = run_boredom_proxy(workdir=tmp_path / "work", report_dir=tmp_path / "reports")
    by_name = {step["name"]: step for step in doc["steps"]}

    for name in (
        "confused_player_can_continue",
        "one_more_click_ready",
        "reward_visible",
        "next_goal_visible",
        "report_path_visible",
        "proof_path_visible",
        "player_copy_not_raw",
        "dev_dump_not_primary",
        "progression_source_ready",
        "human_handoff_ready",
    ):
        assert by_name[name]["ok"] is True, by_name[name]


def test_boredom_proxy_bot_classification_is_fail_closed_v1() -> None:
    assert classify_boredom(100, []) == "BOREDOM_RISK_LOW"
    assert classify_boredom(80, ["reward_visible"]) == "BOREDOM_RISK_MEDIUM"
    assert classify_boredom(80, ["next_goal_visible"]) == "BOREDOM_RISK_HIGH"
    assert classify_boredom(60, []) == "BOREDOM_RISK_HIGH"


def test_boredom_proxy_bot_does_not_claim_fun_truth_v1(tmp_path: Path) -> None:
    doc = run_boredom_proxy(workdir=tmp_path / "work", report_dir=tmp_path / "reports")
    guardrails = "\n".join(doc["guardrails"]).lower()

    assert "cannot prove fun" in guardrails
    assert doc["determinism"]["random"] is False
    assert doc["determinism"]["direct_core_state_mutation"] is False
