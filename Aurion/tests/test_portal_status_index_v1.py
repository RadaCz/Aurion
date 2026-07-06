"""Patch 695 — Portal Status Index has alpha evidence links."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_HTML = (ROOT / "aurion_web" / "status" / "index.html").read_text(encoding="utf-8")


def test_status_index_has_alpha_evidence_card_v1():
    assert "alphaDashCard" in _HTML or "Alpha Evidence" in _HTML


def test_status_index_has_alpha_evidence_link_v1():
    assert "alpha_evidence.html" in _HTML


def test_status_index_has_proof_hub_link_v1():
    assert "proofs.html" in _HTML


def test_status_index_has_back_to_portal_v1():
    assert 'href="/"' in _HTML or 'href="/"' in _HTML or "Back to Portal" in _HTML
