"""Patch 706 — Known Limitations Hard Gate tests.

Known limitations must be visible in BOTH the documentation and the Portal, and
must stay consistent with the Game MVP Matrix (no "not yet implemented" claim
for a system the matrix reports implemented).
"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_DOC = ROOT / "reports" / "KNOWN_LIMITATIONS_ALPHA.md"
_PORTAL = ROOT / "aurion_web" / "index.html"


def test_known_limitations_doc_exists_v1():
    assert _DOC.exists()


def test_known_limitations_doc_lists_core_systems_v1():
    text = _DOC.read_text(encoding="utf-8").lower()
    for kw in ("pvp", "dao", "studio", "telegram", "mafia", "hero", "research"):
        assert kw in text, f"known limitations missing {kw!r}"


def test_known_limitations_doc_has_no_public_launch_v1():
    text = _DOC.read_text(encoding="utf-8").lower()
    assert "no public launch" in text


def test_known_limitations_visible_in_portal_v1():
    src = _PORTAL.read_text(encoding="utf-8")
    assert 'id="limitationsSection"' in src
    for kw in ("PvP", "DAO", "Studio", "Telegram"):
        assert kw in src


def test_known_limitations_consistent_with_matrix_v1():
    """If the Game MVP Matrix marks a system implemented, the limitations doc
    must not say it is 'not yet implemented'."""
    matrix_path = ROOT / "reports" / "game_mvp_matrix_650.json"
    if not matrix_path.exists():
        return  # nothing to reconcile against
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    implemented = {
        str(r.get("slug") or "")
        for r in matrix.get("results", [])
        if isinstance(r, dict) and r.get("ok") is True
    }
    doc = _DOC.read_text(encoding="utf-8")
    for fragment, forbidden in (
        ("hero", "Hero: not yet implemented"),
        ("research", "Research: not yet implemented"),
        ("crafting", "Crafting/Shards: not yet implemented"),
    ):
        if any(fragment in slug for slug in implemented):
            assert forbidden not in doc, (
                f"known limitations contradicts matrix for {fragment!r}"
            )


def test_known_limitations_doc_points_to_feedback_v1():
    text = _DOC.read_text(encoding="utf-8")
    assert "alpha_feedback" in text or "ALPHA_REGRESSION_LEDGER" in text
