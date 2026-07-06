"""v700 — scene authority: illustrated field ring is default renderer."""

from pathlib import Path

from tests.play_client_src import play_client_js

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_default_village_uses_field_ring_not_cards_only():
    src = _read("js/village.js")
    assert "travian-fields-cards-only" not in src
    assert "travian-interior-cards-only" not in src
    assert "isoRing-fields travian-fields-ring" in src
    assert "interior-platform" in src


def test_play_scene_css_linked():
    html = _read("play.html")
    assert "play-scene.css" in html


def test_travian_css_no_redundant_shell_import():
    css = _read("play-travian.css")
    assert "@import" not in css


def test_sieges_reads_backend_key():
    src = _read("js/travel.js")
    assert "st.sieges" in src
    assert "sieges_view" in src


def test_scene_wiring_in_bundle():
    bundle = play_client_js()
    assert "village-scene-full" in bundle
    assert "landscape-backdrop" in bundle or "renderLandscapeBackdrop" in bundle
