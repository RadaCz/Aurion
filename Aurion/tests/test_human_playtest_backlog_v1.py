from __future__ import annotations

import json
from pathlib import Path

from tools.human_playtest_backlog_v1 import build_backlog, load_triage, write_backlog
from tools.human_playtest_triage_v1 import REQUIRED_ANSWER_IDS, build_answers_template, classify_triage


def _filled_answers(*, issues: list[dict[str, str]] | None = None) -> dict[str, object]:
    doc = build_answers_template(tester_id="tester_backlog", build_version="v19-test")
    doc["session_minutes"] = 18
    doc["answers"] = {qid: f"human answer for {qid}" for qid in REQUIRED_ANSWER_IDS}
    doc["issues"] = list(issues or [])
    return doc


def test_human_playtest_backlog_waits_for_filled_human_packet_v1(tmp_path: Path) -> None:
    triage = classify_triage(build_answers_template(build_version="v619"))
    backlog = build_backlog(triage)

    assert backlog["schema"] == "human_playtest_backlog_v1"
    assert backlog["ok"] is True
    assert backlog["verdict"] == "HUMAN_PLAYTEST_BACKLOG_WAITING_FOR_INPUT"
    assert backlog["implementation_mode"] == "WAIT_FOR_FILLED_MANUAL_PACKET"
    assert backlog["ready_for_feature_work"] is False
    assert backlog["backlog"] == []
    assert set(backlog["missing_answers"]) == set(REQUIRED_ANSWER_IDS)
    assert any("Fill reports/manual_playtest_packet" in action for action in backlog["next_actions"])


def test_human_playtest_backlog_turns_p0_triage_into_acceptance_criteria_v1(tmp_path: Path) -> None:
    triage = classify_triage(
        _filled_answers(
            issues=[
                {
                    "severity": "P0",
                    "surface": "report",
                    "summary": "I clicked build but could not find the result report.",
                    "evidence": "Reports tab was not noticed within 30 seconds.",
                    "suggested_fix": "Make latest report CTA dominant after every action.",
                }
            ]
        )
    )
    backlog = build_backlog(triage)

    assert backlog["verdict"] == "HUMAN_PLAYTEST_BACKLOG_P0_READY"
    assert backlog["implementation_mode"] == "FIX_P0_ONLY"
    assert backlog["ready_for_feature_work"] is False
    assert backlog["counts"]["P0"] == 1
    item = backlog["backlog"][0]
    assert item["id"] == "HUMAN-P0-001"
    assert item["surface"] == "report"
    assert any("Report Journal" in c for c in item["acceptance_criteria"])
    assert any("No P0" in c for c in item["acceptance_criteria"])


def test_human_playtest_backlog_turns_p1_triage_into_polish_queue_v1(tmp_path: Path) -> None:
    triage = classify_triage(
        _filled_answers(
            issues=[
                {
                    "severity": "P1",
                    "surface": "copy",
                    "summary": "The result text felt technical after travel.",
                    "evidence": "I understood it, but it felt like a log line.",
                    "suggested_fix": "Rewrite latest action copy as a player-facing sentence.",
                }
            ]
        )
    )
    backlog = build_backlog(triage)

    assert backlog["verdict"] == "HUMAN_PLAYTEST_BACKLOG_P1_READY"
    assert backlog["implementation_mode"] == "FIX_P1_POLISH"
    assert backlog["backlog"][0]["severity"] == "P1"
    assert any("raw command token" in c for c in backlog["backlog"][0]["acceptance_criteria"])


def test_human_playtest_backlog_clear_allows_next_alpha_step_and_queues_p2_v1(tmp_path: Path) -> None:
    triage = classify_triage(
        _filled_answers(
            issues=[
                {
                    "severity": "P2",
                    "surface": "ui",
                    "summary": "The report panel could use stronger contrast.",
                    "evidence": "Readable, but visually weak.",
                    "suggested_fix": "Improve report panel hierarchy later.",
                }
            ]
        )
    )
    backlog = build_backlog(triage)

    assert backlog["verdict"] == "HUMAN_PLAYTEST_BACKLOG_CLEAR_FOR_NEXT_ALPHA_STEP"
    assert backlog["ready_for_feature_work"] is True
    assert backlog["counts"]["backlog"] == 1
    assert backlog["backlog"][0]["severity"] == "P2"


def test_human_playtest_backlog_writes_json_md_html_v1(tmp_path: Path) -> None:
    triage = classify_triage(build_answers_template(build_version="v619"))
    triage_path = tmp_path / "triage.json"
    triage_path.write_text(json.dumps(triage, sort_keys=True), encoding="utf-8")

    doc = write_backlog(triage_path=triage_path, report_dir=tmp_path / "backlog")
    loaded = load_triage(triage_path)

    assert loaded["schema"] == "human_playtest_triage_v1"
    assert doc["verdict"] == "HUMAN_PLAYTEST_BACKLOG_WAITING_FOR_INPUT"
    assert (tmp_path / "backlog" / "human_playtest_backlog.json").exists()
    assert (tmp_path / "backlog" / "human_playtest_backlog.md").exists()
    assert (tmp_path / "backlog" / "human_playtest_backlog.html").exists()
    assert (tmp_path / "backlog" / "human_playtest_backlog_latest.md").exists()
