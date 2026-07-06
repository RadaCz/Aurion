"""D2: gear panel must not build executable JS from server strings."""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PANEL = REPO / "aurion_web" / "js" / "gear_panel.js"


def test_gear_panel_no_inline_onclick_handlers() -> None:
    src = PANEL.read_text(encoding="utf-8")
    assert "onclick=" not in src, "inline onclick handlers are forbidden"
    assert re.search(r"onclick\s*=\s*[`'\"]", src) is None


def test_gear_panel_uses_delegated_actions() -> None:
    src = PANEL.read_text(encoding="utf-8")
    assert "data-gear-action" in src
    assert "_gearPanelClick" in src
    assert "addEventListener" in src


def test_gear_panel_no_template_interpolation_in_handlers() -> None:
    src = PANEL.read_text(encoding="utf-8")
    assert "${" not in src
    assert "doGearEquip('" not in src
    assert 'doGearEquip("' not in src
