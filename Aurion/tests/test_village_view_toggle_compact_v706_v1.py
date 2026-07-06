"""Village view toggle is compact dock control, not scene monument."""

from __future__ import annotations

from pathlib import Path

VILLAGE = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "village.js").read_text(encoding="utf-8")
CSS = (Path(__file__).resolve().parents[1] / "aurion_web" / "play-travian-ui.css").read_text(encoding="utf-8")


def test_village_toggle_uses_single_authority_class():
    assert 'el("div","village-view-dock")' in VILLAGE
    assert "view-toggle-pill village-view-dock" not in VILLAGE


def test_village_toggle_is_compact_not_scene_object():
    assert "max-width:320px" in CSS
    assert "height:34px" in CSS
    assert "min-width:92px" in CSS
