"""Patch 704 — Operator Runbook tests."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_DOC = (ROOT / "OPERATOR_RUNBOOK_ALPHA.md")


def test_operator_runbook_exists_v1():
    assert _DOC.exists()


def test_operator_runbook_has_all_sections_v1():
    text = _DOC.read_text(encoding="utf-8").lower()
    for section in ("install", "run", "reset", "test", "evidence",
                    "package", "known failure", "logs", "report a bug"):
        assert section in text, f"runbook missing section: {section!r}"


def test_operator_runbook_references_reset_cmd_v1():
    text = _DOC.read_text(encoding="utf-8")
    assert "RUN_RESET_ALPHA_STATE.cmd" in text


def test_operator_runbook_references_feedback_intake_v1():
    text = _DOC.read_text(encoding="utf-8")
    assert "alpha_feedback" in text


def test_operator_runbook_references_ports_v1():
    text = _DOC.read_text(encoding="utf-8")
    assert "7070" in text and "8080" in text and "8098" in text
