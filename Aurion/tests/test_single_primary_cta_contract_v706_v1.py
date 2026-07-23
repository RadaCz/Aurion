"""Only one primary CTA surface at a time.

UI-diet slice C merged the "what now" surface: the taskmaster (goal + one CTA) is THE primary CTA,
and the duplicate floating next-action chip is no longer loaded by play.html. This contract now
guards that single-CTA reality: the one CTA stands down under blocking overlays, victory hides its
panel, and no competing chip is mounted.
"""

from __future__ import annotations

from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "aurion_web"
TASKMASTER = (WEB / "js" / "taskmaster_dock.js").read_text(encoding="utf-8")
SHELL = (WEB / "js" / "shell.js").read_text(encoding="utf-8")
PLAY = (WEB / "play.html").read_text(encoding="utf-8")


def test_taskmaster_stands_down_under_blocking_overlay():
    # The single CTA must not compete with a modal / victory / bottom-sheet overlay.
    assert "hasBlockingOverlay" in TASKMASTER


def test_victory_hides_the_cta_panel():
    # On a victory moment the whole edge panel (which holds the taskmaster CTA) is hidden.
    assert "travianEdgePanel" in SHELL
    assert "victory-active" in SHELL
    assert "taskmasterDock" in SHELL


def test_no_competing_next_action_chip_is_loaded():
    # The duplicate floating chip is removed from the play client — one CTA surface, not two.
    assert "next_action_chip.js" not in PLAY
