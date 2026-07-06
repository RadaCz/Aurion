"""Victory overlay hides competing CTAs."""

from __future__ import annotations

from pathlib import Path

SHELL = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "shell.js").read_text(encoding="utf-8")


def test_victory_overlay_hides_competing_ctas():
    assert '"nextActionChip"' in SHELL
    assert '"taskmasterDock"' in SHELL
    assert '"buildQueueDock"' in SHELL
    assert 'style.display="none"' in SHELL


def test_dismiss_victory_restores_ctas():
    assert "delete e.dataset.prevDisplay" in SHELL
