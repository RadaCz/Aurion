"""Verify that new player-facing frontend pages exist and have valid HTML structure."""
from __future__ import annotations

from pathlib import Path


def _web_root() -> Path:
    return Path(__file__).resolve().parents[1] / "aurion_web"


def _page(rel: str) -> Path:
    return _web_root() / rel


def _read(rel: str) -> str:
    return _page(rel).read_text(encoding="utf-8")


def test_battle_page_exists_and_has_canvas() -> None:
    """Battle Arena page exists and contains a canvas element for animation."""
    html = _read("game/battle.html")
    assert "<canvas" in html
    assert "battle-canvas" in html
    assert "Battle Arena" in html


def test_battle_page_has_phaser_style_game_loop() -> None:
    """Battle page has requestAnimationFrame loop (Phaser-style game loop)."""
    html = _read("game/battle.html")
    assert "requestAnimationFrame" in html
    assert "buildDemoBattle" in html


def test_battle_page_has_api_load() -> None:
    """Battle page can load real battle data from the game API."""
    html = _read("game/battle.html")
    assert "loadFromApi" in html
    assert "/api/game/me" in html


def test_battle_page_has_replay_controls() -> None:
    """Battle page has replay and speed controls."""
    html = _read("game/battle.html")
    assert "btn-replay" in html
    assert "speed-sel" in html


def test_crypto_page_exists_and_has_payment_ui() -> None:
    """Crypto payment page exists with address display and status checking."""
    html = _read("studio/crypto.html")
    assert "Crypto Payment" in html
    assert "address-display" in html
    assert "btn-check" in html


def test_crypto_page_has_tx_verify() -> None:
    """Crypto payment page allows pasting a TX hash for manual verification."""
    html = _read("studio/crypto.html")
    assert "tx-hash-input" in html
    assert "payment_notify" in html


def test_crypto_page_has_step_instructions() -> None:
    """Crypto payment page has numbered step instructions."""
    html = _read("studio/crypto.html")
    assert "How crypto payment works" in html
    assert "MetaMask" in html or "wallet" in html.lower()


def test_referral_page_exists_and_has_code_display() -> None:
    """Referral page exists with code display and redeem form."""
    html = _read("studio/referral.html")
    assert "Referral" in html
    assert "code-big" in html
    assert "btn-redeem" in html


def test_referral_page_has_stats() -> None:
    """Referral page shows referral stats (count and keys earned)."""
    html = _read("studio/referral.html")
    assert "stat-referrals" in html
    assert "stat-keys" in html
    assert "dungeon key" in html


def test_referral_page_calls_correct_api_endpoints() -> None:
    """Referral page uses /auth/referral and /auth/referral/redeem endpoints."""
    html = _read("studio/referral.html")
    assert "/auth/referral" in html
    assert "/auth/referral/redeem" in html


def test_game_index_links_to_battle() -> None:
    """Game launcher page links to the Battle Arena."""
    html = _read("game/index.html")
    assert "battle.html" in html
    assert "Battle Arena" in html


def test_studio_index_links_to_crypto_and_referral() -> None:
    """Studio launcher page links to both the crypto payment and referral pages."""
    html = _read("studio/index.html")
    assert "crypto.html" in html
    assert "referral.html" in html
