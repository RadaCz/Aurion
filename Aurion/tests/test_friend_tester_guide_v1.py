"""Patch 705 — Friend Tester Guide tests."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_DOC = (ROOT / "FRIEND_TESTER_GUIDE.md")


def test_friend_tester_guide_exists_v1():
    assert _DOC.exists()


def test_friend_tester_guide_has_journey_sections_v1():
    text = _DOC.read_text(encoding="utf-8").lower()
    for section in ("what to open", "what to click", "what you should see",
                    "what to send back", "not done yet"):
        assert section in text, f"tester guide missing: {section!r}"


def test_friend_tester_guide_mentions_portal_url_v1():
    text = _DOC.read_text(encoding="utf-8")
    assert "127.0.0.1:8080" in text


def test_friend_tester_guide_lists_limitations_v1():
    text = _DOC.read_text(encoding="utf-8").lower()
    # must warn testers what not to report
    assert "pvp" in text and "dao" in text and "payment" in text


def test_friend_tester_guide_avoids_internal_jargon_v1():
    text = _DOC.read_text(encoding="utf-8")
    # No raw internal tokens that would confuse a non-technical tester.
    for jargon in ("tick_runner", "canonical_dumps", "guard_repo_write", "PATCH_RULESET"):
        assert jargon not in text, f"tester guide leaks internal jargon: {jargon!r}"
