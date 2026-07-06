"""Polish Gate: portal + studio polish artifacts (player-first landing)."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_PORTAL = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
_STUDIO_PRODUCTS = (ROOT / "studio" / "ui" / "products.html").read_text(encoding="utf-8")


# --- Player-first start (was: dev quick-start with service.py) ---

def test_polish_portal_has_player_start_v1():
    assert "Play Now" in _PORTAL and "/game/?autostart=1" in _PORTAL


def test_polish_portal_has_list_items_v1():
    count = _PORTAL.count("<li>")
    assert count >= 3, f"expected >= 3 <li> items, got {count}"


# --- Studio get-started ---

def test_polish_studio_products_has_get_started_v1():
    assert "studioGetStarted" in _STUDIO_PRODUCTS


# --- Report quality tool exists ---

def test_polish_report_md_quality_tool_exists_v1():
    assert (ROOT / "tools" / "report_md_quality_v1.py").exists()


# --- Limitations section completeness (honest early-access framing) ---

def test_polish_limitations_has_hero_note_v1():
    assert "Hero" in _PORTAL or "hero" in _PORTAL.lower()


def test_polish_limitations_has_research_note_v1():
    assert "Research" in _PORTAL or "RESEARCH" in _PORTAL


def test_polish_limitations_has_no_public_launch_v1():
    assert "No public launch" in _PORTAL or "no public launch" in _PORTAL.lower()


def test_polish_limitations_has_wired_not_finished_explanation_v1():
    assert "wired" in _PORTAL and "finished" in _PORTAL


# --- General: copy clarity tool exists ---

def test_polish_copy_clarity_tool_exists_v1():
    assert (ROOT / "tools" / "copy_clarity_check_v1.py").exists()


# --- Portal reports dir exists ---

def test_polish_reports_dir_exists_v1():
    assert (ROOT / "reports").exists()
