"""Patch 707 — Alpha Evidence Dashboard v2: shows gates + tester resources."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_HTML = (ROOT / "aurion_web" / "status" / "alpha_evidence.html").read_text(encoding="utf-8")


def test_dashboard_shows_closed_alpha_gate_v1():
    assert "closed_alpha_gate_v1.json" in _HTML


def test_dashboard_shows_product_demo_v1():
    assert "product_demo_632.json" in _HTML


def test_dashboard_shows_game_mvp_matrix_v1():
    assert "game_mvp_matrix_650.json" in _HTML


def test_dashboard_shows_studio_saas_matrix_v1():
    assert "studio_saas_matrix_671.json" in _HTML


def test_dashboard_shows_known_limitations_v1():
    assert "Known Limitations" in _HTML


def test_dashboard_has_tester_resources_section_v1():
    assert "testerResources" in _HTML or "Tester Resources" in _HTML


def test_dashboard_links_tester_guide_v1():
    assert "FRIEND_TESTER_GUIDE.md" in _HTML


def test_dashboard_links_operator_runbook_v1():
    assert "OPERATOR_RUNBOOK_ALPHA.md" in _HTML


def test_dashboard_links_known_limitations_doc_v1():
    assert "KNOWN_LIMITATIONS_ALPHA.md" in _HTML


def test_dashboard_links_feedback_intake_v1():
    assert "alpha_feedback" in _HTML
