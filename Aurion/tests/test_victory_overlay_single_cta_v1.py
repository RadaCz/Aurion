"""Victory overlay hides competing CTAs."""

from __future__ import annotations

from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "aurion_web"
SHELL = (WEB / "js" / "shell.js").read_text(encoding="utf-8")
UI_CSS = (WEB / "play-travian-ui.css").read_text(encoding="utf-8")


def test_victory_overlay_hides_competing_ctas():
    # The victory moment sets body.victory-active and hides the taskmaster dock in JS...
    assert "victory-active" in SHELL
    assert '"taskmasterDock"' in SHELL
    assert 'style.display="none"' in SHELL
    # ...and the remaining competing CTAs (next-action chip + dock) are suppressed by CSS keyed on
    # victory-active. The UI diet moved that hide from an explicit shell.js list into
    # play-travian-ui.css, so a single victory CTA stands alone. (Chip stays gone — do not re-add it.)
    assert "victory-active #nextActionChip" in UI_CSS


def test_dismiss_victory_restores_ctas():
    assert "delete e.dataset.prevDisplay" in SHELL
