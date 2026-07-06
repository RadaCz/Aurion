"""Reviewer evidence lives on the Status surface, not the player landing.

The Alpha Evidence dashboard + Proof Hub are reviewer/auditor artifacts. They
remain reachable from /status/, but must NOT clutter the player/customer landing.
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_PORTAL = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
_STATUS = (ROOT / "aurion_web" / "status" / "index.html").read_text(encoding="utf-8")


def test_alpha_evidence_dashboard_exists_v1():
    assert (ROOT / "aurion_web" / "status" / "alpha_evidence.html").exists()


def test_status_links_alpha_evidence_v1():
    assert "alpha_evidence.html" in _STATUS


def test_status_links_proof_hub_v1():
    assert "proofs.html" in _STATUS


def test_player_landing_free_of_reviewer_evidence_v1():
    assert "alpha_evidence.html" not in _PORTAL
    assert "for reviewers" not in _PORTAL.lower()
