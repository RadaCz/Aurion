"""Map loading shows skeleton grid, not empty spinner."""

from __future__ import annotations

from pathlib import Path

WORLD = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "world.js").read_text(encoding="utf-8")
CSS = (Path(__file__).resolve().parents[1] / "aurion_web" / "play-scene.css").read_text(encoding="utf-8")


def test_map_skeleton_renderer_exists():
    assert "function renderMapSkeleton()" in WORLD
    assert "renderMapSkeleton()" in WORLD
    assert "map-skeleton-grid" in WORLD


def test_map_skeleton_css_present():
    assert "map-skeleton-scene" in CSS
    assert "map-skeleton-tile" in CSS
