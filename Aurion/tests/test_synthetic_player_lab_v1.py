from __future__ import annotations

import json
from pathlib import Path

from tools.synthetic_player_lab_v1 import run_lab


def test_synthetic_player_lab_static_passes_current_public_ui_v1(tmp_path: Path) -> None:
    doc = run_lab(report_dir=tmp_path / "reports")

    assert doc["schema"] == "synthetic_player_lab_v1"
    assert doc["verdict"] in {"SYNTHETIC_PLAYER_READY", "SYNTHETIC_PLAYER_NEEDS_P1_POLISH"}
    assert doc["verdict"] == "SYNTHETIC_PLAYER_READY"
    assert doc["engagement_proxy_score"] == 100
    assert doc["failed_steps"] == []
    assert doc["counts"]["P0"] == 0
    assert doc["counts"]["P1"] == 0


def test_synthetic_player_lab_writes_canonical_reports_v1(tmp_path: Path) -> None:
    doc = run_lab(report_dir=tmp_path / "reports")
    json_path = tmp_path / "reports" / "synthetic_player_lab_v1.json"
    md_path = tmp_path / "reports" / "synthetic_player_lab_v1.md"
    html_path = tmp_path / "reports" / "synthetic_player_lab_v1.html"

    assert json_path.exists()
    assert md_path.exists()
    assert html_path.exists()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    assert raw["verdict"] == doc["verdict"]
    assert "Aurion Synthetic Player Lab" in md_path.read_text(encoding="utf-8")
    assert "Aurion Synthetic Player Lab" in html_path.read_text(encoding="utf-8")


def test_synthetic_player_lab_has_required_new_player_signals_v1(tmp_path: Path) -> None:
    doc = run_lab(report_dir=tmp_path / "reports")
    by_name = {step["name"]: step for step in doc["steps"]}

    for name in (
        "primary_cta_visible",
        "first_10_min_plan_visible",
        "reward_panel_visible",
        "next_step_panel_visible",
        "report_replay_proof_discoverable",
        "dev_tools_folded",
        "primary_surface_not_dev_dump",
        "player_copy_present",
        "map_action_surface_present",
    ):
        assert by_name[name]["ok"] is True, by_name[name]


def test_synthetic_player_lab_does_not_claim_fun_truth_v1(tmp_path: Path) -> None:
    doc = run_lab(report_dir=tmp_path / "reports")
    guardrails = "\n".join(doc["guardrails"]).lower()

    assert "cannot prove fun" in guardrails
    assert doc["determinism"]["direct_core_state_mutation"] is False
    assert doc["determinism"]["random"] is False
    assert doc["determinism"]["wall_clock_used_for_truth"] is False
