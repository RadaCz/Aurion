"""Portal Phase 8.1 — landing at / with Game vs Studio CTAs."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_INDEX = ROOT / "aurion_web" / "index.html"


def _src() -> str:
    assert _INDEX.is_file(), "aurion_web/index.html missing"
    return _INDEX.read_text(encoding="utf-8")


def test_portal_index_exists_v1() -> None:
    assert _INDEX.is_file()


def test_portal_landing_has_play_and_studio_links_v1() -> None:
    src = _src()
    assert "/play.html" in src, "missing Play Strategy link to /play.html"
    assert "/studio/" in src, "missing Aurion Studio link to /studio/"


def test_portal_landing_has_cta_testids_v1() -> None:
    src = _src()
    assert 'data-testid="portal-play"' in src
    assert 'data-testid="portal-studio"' in src
    assert 'data-testid="portal-studio-templates"' in src
    assert 'data-testid="portal-onboard-primary"' in src
    assert 'data-testid="portal-built-on-engine"' in src
    assert 'data-testid="portal-proofs-link"' in src
    assert 'href="/onboard.html"' in src
    assert 'href="/status/proofs.html"' in src
