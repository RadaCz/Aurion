from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.human_playtest_triage_v1 import (
    REQUIRED_ANSWER_IDS,
    build_answers_template,
    classify_triage,
    load_answers,
    write_template,
    write_triage,
)


def _filled_answers(**overrides: object) -> dict[str, object]:
    doc = build_answers_template(tester_id="tester_001", build_version="v18-test")
    doc["session_minutes"] = 18
    doc["tunnel_url"] = "https://example.invalid/game/"
    doc["answers"] = {qid: f"human answer for {qid}" for qid in REQUIRED_ANSWER_IDS}
    doc["operator_verdict"] = "The route is understandable enough for the next polish pass."
    doc.update(overrides)
    return doc


def test_human_playtest_triage_template_is_incomplete_until_human_answers_v1(tmp_path: Path) -> None:
    template_path = tmp_path / "manual_playtest_answers_template.json"
    write_template(out_path=template_path, tester_id="friend_001", build_version="v618")

    loaded = load_answers(template_path)
    triage = classify_triage(loaded)

    assert triage["schema"] == "human_playtest_triage_v1"
    assert triage["ok"] is False
    assert triage["verdict"] == "HUMAN_PLAYTEST_TRIAGE_INCOMPLETE"
    assert set(triage["missing_answers"]) == set(REQUIRED_ANSWER_IDS)
    assert triage["ready_for_next_patch"] is False


def test_human_playtest_triage_clear_when_answers_complete_and_no_p0_p1_v1(tmp_path: Path) -> None:
    answers_path = tmp_path / "answers.json"
    answers_path.write_text(json.dumps(_filled_answers(), sort_keys=True), encoding="utf-8")

    triage = write_triage(answers_path=answers_path, report_dir=tmp_path / "triage")

    assert triage["ok"] is True
    assert triage["verdict"] == "HUMAN_PLAYTEST_TRIAGE_CLEAR"
    assert triage["ready_for_next_patch"] is True
    assert triage["issue_counts"] == {"P0": 0, "P1": 0, "P2": 0}
    assert (tmp_path / "triage" / "human_playtest_triage.json").exists()
    assert (tmp_path / "triage" / "human_playtest_triage.md").exists()
    assert (tmp_path / "triage" / "human_playtest_triage.html").exists()
    assert (tmp_path / "triage" / "human_playtest_triage_latest.md").exists()


def test_human_playtest_triage_p0_blocks_next_patch_v1(tmp_path: Path) -> None:
    answers = _filled_answers(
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
    answers_path = tmp_path / "answers.json"
    answers_path.write_text(json.dumps(answers, sort_keys=True), encoding="utf-8")

    triage = write_triage(answers_path=answers_path, report_dir=tmp_path / "triage")

    assert triage["ok"] is True
    assert triage["verdict"] == "HUMAN_PLAYTEST_TRIAGE_P0_BLOCKED"
    assert triage["ready_for_next_patch"] is False
    assert triage["issue_counts"]["P0"] == 1
    ledger = (tmp_path / "triage" / "human_playtest_triage_latest.md").read_text(encoding="utf-8")
    assert "I clicked build but could not find the result report." in ledger
    assert "Make latest report CTA dominant" in ledger


def test_human_playtest_triage_p1_requires_polish_before_next_patch_v1(tmp_path: Path) -> None:
    answers = _filled_answers(
        issues=[
            {
                "severity": "P1",
                "surface": "copy",
                "summary": "The next hint was understandable but too technical.",
                "evidence": "It mentioned proof before I knew what proof meant.",
                "suggested_fix": "Explain proof as battle/result evidence in player copy.",
            }
        ]
    )
    answers_path = tmp_path / "answers.json"
    answers_path.write_text(json.dumps(answers, sort_keys=True), encoding="utf-8")

    triage = write_triage(answers_path=answers_path, report_dir=tmp_path / "triage")

    assert triage["ok"] is True
    assert triage["verdict"] == "HUMAN_PLAYTEST_TRIAGE_P1_FIX_REQUIRED"
    assert triage["ready_for_next_patch"] is False
    assert triage["issue_counts"]["P1"] == 1


def test_human_playtest_triage_rejects_invalid_severity_v1(tmp_path: Path) -> None:
    answers = _filled_answers(issues=[{"severity": "P9", "surface": "ui", "summary": "invalid"}])
    answers_path = tmp_path / "answers.json"
    answers_path.write_text(json.dumps(answers, sort_keys=True), encoding="utf-8")

    with pytest.raises(ValueError, match="severity"):
        load_answers(answers_path)


def test_human_playtest_triage_can_parse_manual_notes_markdown_v1(tmp_path: Path) -> None:
    lines: list[str] = ["# notes", ""]
    for qid in REQUIRED_ANSWER_IDS:
        lines.extend([f"### {qid} [P1]", "Prompt", "", "Answer:", f"answered {qid}", ""])
    lines.extend(["## Final triage", "", "- P0:", "- P1: reward felt weak", "- P2: color could be nicer"])
    notes = tmp_path / "manual_playtest_notes.md"
    notes.write_text("\n".join(lines) + "\n", encoding="utf-8")

    triage = classify_triage(load_answers(notes))

    assert triage["verdict"] == "HUMAN_PLAYTEST_TRIAGE_P1_FIX_REQUIRED"
    assert triage["issue_counts"] == {"P0": 0, "P1": 1, "P2": 1}
    assert triage["missing_answers"] == []
