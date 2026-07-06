"""Patch 701 — Closed Alpha Feedback Intake validator tests."""
from __future__ import annotations
import json
import pytest
from pathlib import Path
from tools.alpha_feedback_validate_v1 import validate_feedback, validate_dir, _FEEDBACK_DIR

ROOT = Path(__file__).resolve().parents[1]


def _valid_doc() -> dict:
    return {
        "schema": "alpha_feedback_v1",
        "tester": "friend_001",
        "area": "game",
        "severity": "P1",
        "title": "Cannot finish first village build",
        "steps": ["Open portal", "Play Game", "Build farm"],
        "expected": "Farm build completes",
        "actual": "Build never finishes",
    }


def test_feedback_valid_doc_has_no_errors_v1():
    assert validate_feedback(_valid_doc()) == []


def test_feedback_rejects_wrong_schema_v1():
    d = _valid_doc()
    d["schema"] = "something_else"
    errs = validate_feedback(d)
    assert any("schema" in e for e in errs)


def test_feedback_rejects_missing_steps_v1():
    d = _valid_doc()
    del d["steps"]
    errs = validate_feedback(d)
    assert any("steps" in e for e in errs)


def test_feedback_rejects_empty_steps_v1():
    d = _valid_doc()
    d["steps"] = []
    errs = validate_feedback(d)
    assert any("steps" in e for e in errs)


def test_feedback_rejects_bad_area_v1():
    d = _valid_doc()
    d["area"] = "spaceship"
    errs = validate_feedback(d)
    assert any("area" in e for e in errs)


def test_feedback_rejects_bad_severity_v1():
    d = _valid_doc()
    d["severity"] = "P9"
    errs = validate_feedback(d)
    assert any("severity" in e for e in errs)


def test_feedback_rejects_just_doesnt_work_v1():
    """The hard rule: a bug with no steps/expected/actual is invalid."""
    d = {"schema": "alpha_feedback_v1", "tester": "x", "area": "game",
         "severity": "P0", "title": "broken", "actual": "doesn't work"}
    errs = validate_feedback(d)
    assert errs, "a bare 'doesn't work' report must be rejected"


def test_feedback_rejects_missing_expected_actual_v1():
    d = _valid_doc()
    del d["expected"]
    del d["actual"]
    errs = validate_feedback(d)
    assert any("expected" in e for e in errs)
    assert any("actual" in e for e in errs)


def test_feedback_evidence_optional_v1():
    d = _valid_doc()
    assert validate_feedback(d) == []  # no evidence is fine
    d["evidence"] = "reports/x.md"
    assert validate_feedback(d) == []  # string evidence is fine


def test_feedback_tool_exists_v1():
    assert (ROOT / "tools" / "alpha_feedback_validate_v1.py").exists()


def test_feedback_dir_exists_with_readme_v1():
    assert _FEEDBACK_DIR.exists()
    assert (_FEEDBACK_DIR / "README.md").exists()


def test_feedback_committed_samples_are_valid_v1(tmp_path):
    """Every committed *.json under reports/alpha_feedback/ must validate."""
    doc = validate_dir(feedback_dir=_FEEDBACK_DIR, report_path=tmp_path / "intake.json")
    assert doc["ok"], f"invalid committed feedback files: {doc['invalid_files']}"


def test_feedback_intake_report_schema_v1(tmp_path):
    doc = validate_dir(feedback_dir=_FEEDBACK_DIR, report_path=tmp_path / "intake.json")
    assert doc["schema"] == "alpha_feedback_intake_v1"
    assert "results" in doc
