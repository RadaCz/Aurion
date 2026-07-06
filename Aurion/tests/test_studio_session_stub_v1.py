"""Portal Phase 8.4 — shared guest session stub (game ↔ studio, localStorage)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_STUB = ROOT / "aurion_web" / "js" / "session_guest_stub.js"
_API = ROOT / "aurion_web" / "js" / "api.js"
_SHELL = ROOT / "aurion_web" / "js" / "shell.js"
_PLAY = ROOT / "aurion_web" / "play.html"
_STUDIO = ROOT / "aurion_web" / "studio" / "index.html"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_session_guest_stub_module_v1() -> None:
    js = _read(_STUB)
    assert "aurion.session.guest" in js
    assert "player_id" in js
    assert "ts" in js
    assert "localStorage.setItem" in js
    assert "localStorage.getItem" in js
    assert 'data-testid="studio-guest-continue"' in js or "studio-guest-continue" in js
    assert "/play.html" in js
    assert "Continue as " in js


def test_play_boot_writes_guest_session_stub_v1() -> None:
    html = _read(_PLAY)
    assert "session_guest_stub.js" in html
    api = _read(_API)
    assert "AurionGuestSession" in api
    assert "write" in api
    shell = _read(_SHELL)
    assert "AurionGuestSession" in shell


def test_studio_index_reads_guest_session_stub_v1() -> None:
    html = _read(_STUDIO)
    assert "session_guest_stub.js" in html
    assert 'data-testid="studio-guest-continue-mount"' in html
    assert "AurionGuestSession.renderChip" in html
