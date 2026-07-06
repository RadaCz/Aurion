"""Portal Phase 8.2 — guest + account registration stub."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_ONBOARD = ROOT / "aurion_web" / "onboard.html"
_PLAY = ROOT / "aurion_web" / "play.html"
_PORTAL_JS = ROOT / "aurion_web" / "js" / "onboard_portal.js"
_BANNER_JS = ROOT / "aurion_web" / "js" / "onboard_banner.js"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_portal_onboard_page_exists_v1() -> None:
    assert _ONBOARD.is_file()


def test_portal_onboard_guest_and_account_form_v1() -> None:
    src = _read(_ONBOARD)
    assert 'data-testid="portal-guest"' in src
    assert "/play.html?onboard=1" in src
    assert 'data-testid="portal-create-account"' in src
    assert 'type="email"' in src
    assert "Continue as guest" in src or 'portal.onboard.guest' in src


def test_portal_onboard_stores_pending_in_localstorage_v1() -> None:
    js = _read(_PORTAL_JS)
    assert "aurion.account.pending" in js
    assert "localStorage.setItem" in js


def test_portal_onboard_coming_soon_i18n_v1() -> None:
    js = _read(_PORTAL_JS)
    en = _read(_EN)
    assert "portal.onboard.comingSoon" in js
    assert "portal.onboard.comingSoon" in en


def test_play_html_onboard_banner_v1() -> None:
    html = _read(_PLAY)
    assert "onboardBanner" in html
    assert "onboard_banner.js" in html
    banner = _read(_BANNER_JS)
    assert 'onboard") !== "1"' in banner or "onboard') !== '1'" in banner
    assert "/onboard.html" in banner
    assert "onboard-banner-dismiss" in banner
