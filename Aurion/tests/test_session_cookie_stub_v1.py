"""Portal Phase 8.5 — guest session cookie stub (game ↔ studio, same origin)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_STUB = ROOT / "aurion_web" / "js" / "session_guest_stub.js"
_API = ROOT / "aurion_web" / "js" / "api.js"
_STUDIO = ROOT / "aurion_web" / "studio" / "index.html"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_session_cookie_stub_module_v1() -> None:
    js = _read(_STUB)
    assert "aurion_guest" in js
    assert "COOKIE_NAME" in js or 'const COOKIE_NAME = "aurion_guest"' in js
    assert "document.cookie" in js
    assert "Max-Age" in js
    assert "SameSite=Lax" in js
    assert "Path=/" in js
    assert "readGuestCookie" in js
    assert "setGuestCookie" in js
    assert "localStorage.setItem" in js
    assert "localStorage.getItem" in js


def test_play_boot_writes_guest_cookie_on_start_v1() -> None:
    api = _read(_API)
    assert "AurionGuestSession" in api
    assert "AurionGuestSession.write" in api


def test_studio_reads_cookie_or_local_storage_v1() -> None:
    js = _read(_STUB)
    assert "readGuestCookie()" in js
    assert "cookiePid" in js
    assert "localStorage.getItem" in js
    html = _read(_STUDIO)
    assert "session_guest_stub.js" in html
    assert "AurionGuestSession.renderChip" in html
