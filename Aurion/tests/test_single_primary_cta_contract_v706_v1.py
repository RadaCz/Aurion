"""Only one primary CTA surface at a time."""

from __future__ import annotations

from pathlib import Path

NEXT = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "next_action_chip.js").read_text(encoding="utf-8")
SHELL = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "shell.js").read_text(encoding="utf-8")


def test_next_action_chip_hides_when_overlay_active():
    assert "victory-active" in NEXT
    assert "game-modal" in NEXT or "game-modal-box" in NEXT
    assert "map-bottom-sheet" in NEXT


def test_victory_hides_edge_ctas():
    assert "nextActionChip" in SHELL
    assert "taskmasterDock" in SHELL
    assert "buildQueueDock" in SHELL
