"""CSS single-authority guards — no competing dock/footer rules."""

from __future__ import annotations

from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "aurion_web" / "aurion-shell.css").read_text(encoding="utf-8")


def test_build_queue_dock_defined_once():
    assert CSS.count("body.game-play #buildQueueDock{") == 1


def test_task_effect_defined_once():
    assert CSS.count("body.game-play .task-effect{") == 1


def test_map_tile_footer_defined_once():
    assert CSS.count("body.game-play .map-tile-footer{") == 1
