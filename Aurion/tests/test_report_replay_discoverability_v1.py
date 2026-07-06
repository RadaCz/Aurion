from __future__ import annotations

from pathlib import Path

from tools.report_replay_discoverability_v1 import classify_report_replay_verdict, run_report_replay_discoverability


def test_report_replay_discoverability_passes_and_writes_reports_v1(tmp_path: Path) -> None:
    doc = run_report_replay_discoverability(workdir=tmp_path / "wd", report_dir=tmp_path / "reports")

    assert doc["schema"] == "report_replay_discoverability_v1"
    assert doc["ok"] is True
    assert doc["verdict"] == "REPORT_REPLAY_DISCOVERABILITY_PASS"
    assert doc["discoverability_score"] >= 90
    assert doc["proof_surface_score"] >= 90
    assert doc["failed_steps"] == []
    assert doc["proof_flags"]["latest_action_report"] is True
    assert doc["proof_flags"]["build_reports"] is True
    assert doc["proof_flags"]["travel_reports"] is True
    assert doc["proof_flags"]["export_bundle"] is True
    assert doc["proof_flags"]["artifact_index"] is True
    assert doc["proof_flags"]["replay_payload"] is True
    assert doc["proof_flags"]["html_evidence"] is True
    assert doc["proof_flags"]["route_summary"] is True
    assert "what happened" not in doc["what_happened"].lower()
    assert (tmp_path / "reports" / "report_replay_discoverability_report.json").exists()
    assert (tmp_path / "reports" / "report_replay_discoverability_report.md").exists()
    assert (tmp_path / "reports" / "report_replay_discoverability_report.html").exists()


def test_report_replay_verdict_uses_full_state_v1() -> None:
    assert classify_report_replay_verdict(100, 100, []) == "REPORT_REPLAY_DISCOVERABILITY_PASS"
    assert classify_report_replay_verdict(100, 100, ["latest_action_report_discoverable"]) == "REPORT_REPLAY_DISCOVERABILITY_NEEDS_UX_FIX"
    assert classify_report_replay_verdict(80, 80, []) == "REPORT_REPLAY_DISCOVERABILITY_NEEDS_UX_FIX"
    assert classify_report_replay_verdict(60, 100, []) == "REPORT_REPLAY_DISCOVERABILITY_FAIL"
    assert classify_report_replay_verdict(100, 60, []) == "REPORT_REPLAY_DISCOVERABILITY_FAIL"
