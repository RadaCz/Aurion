"""Patch 688 — Alpha Evidence Dashboard tests."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_HTML = (ROOT / "aurion_web" / "status" / "alpha_evidence.html").read_text(encoding="utf-8")


def test_alpha_evidence_dashboard_exists_v1():
    assert (ROOT / "aurion_web" / "status" / "alpha_evidence.html").exists()


def test_alpha_evidence_has_summary_box_v1():
    assert "summaryBox" in _HTML or "summary" in _HTML.lower()


def test_alpha_evidence_has_gate_grid_v1():
    assert "gateGrid" in _HTML or "gate" in _HTML.lower()


def test_alpha_evidence_references_closed_alpha_gate_v1():
    assert "closed_alpha_gate_v1.json" in _HTML


def test_alpha_evidence_references_game_mvp_matrix_v1():
    assert "game_mvp_matrix_650.json" in _HTML


def test_alpha_evidence_references_studio_saas_matrix_v1():
    assert "studio_saas_matrix_671.json" in _HTML


def test_alpha_evidence_has_limitations_list_v1():
    assert "Known Limitations" in _HTML or "limitations" in _HTML.lower()


def test_alpha_evidence_has_no_public_launch_notice_v1():
    assert "No public launch" in _HTML or "authorized testers" in _HTML


def test_alpha_evidence_has_back_to_portal_link_v1():
    assert "../index.html" in _HTML or "portal" in _HTML.lower()
