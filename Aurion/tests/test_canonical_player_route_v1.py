"""CANONICAL_PLAYER_ROUTE gate (Blok 639): every player launcher + the online smoke point at
the SAME canonical client, aurion_web/play.html (single-origin), not the legacy /game web_ui.

Pure static-source checks (no network) so the wiring can't silently drift back to split-brain.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.gate, pytest.mark.contract]

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_online_smoke_has_canonical_player_ui_check() -> None:
    src = _read("tools/aurion_online_smoke_v2.py")
    assert "canonical_player_ui" in src, "online smoke must assert the canonical player client"
    assert "/play.html" in src, "online smoke must GET /play.html"
    # Legacy /game check is kept but renamed so it is clearly not the player path.
    assert "legacy_game_ui" in src


def test_serve_and_smoke_supports_bind() -> None:
    src = _read("tools/serve_and_smoke_v1.py")
    assert "--bind" in src, "canonical launcher must expose --bind for LAN/public beta"


def test_aurion_play_cmd_targets_play_html() -> None:
    src = _read("AURION_PLAY.cmd")
    assert "play_launcher_v1" in src, "AURION_PLAY must use the healthy-stack launcher"
    assert "play.html" in src


def test_public_beta_cmd_is_canonical_not_legacy_game() -> None:
    src = _read("cmd_legacy/RUN_PUBLIC_BETA.cmd")
    # Must launch the canonical single-origin stack and open play.html...
    assert "serve_and_smoke_v1" in src, "public beta must use the canonical single-origin launcher"
    assert "/play.html" in src, "public beta must surface the canonical player URL"
    # ...and must NOT serve the legacy web_ui dashboard directly.
    assert "web_ui" not in src, "public beta must not serve clients/game_api/web_ui anymore"
    assert "/game\n" not in src and "Share URL: http://%AURION_PUBLIC_HOST%:%AURION_PORT%/game" not in src
