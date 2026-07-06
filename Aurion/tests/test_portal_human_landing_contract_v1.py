"""Portal Human Landing Contract: a player-first single-page landing.

Required surfaces for a player/customer: Play Game (autostart), Studio,
Ověřitelnost/Proofs, honest early-access limitations, and a Status link. Dev/
reviewer internals (server ports, CLI demo commands) must NOT appear.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = [pytest.mark.slow_io]

_PORTAL_INDEX = ROOT / "aurion_web" / "index.html"


def _src() -> str:
    assert _PORTAL_INDEX.exists(), "aurion_web/index.html missing"
    return _PORTAL_INDEX.read_text(encoding="utf-8")


def test_portal_landing_has_play_game_link_v1() -> None:
    """Landing has a Play Game / Play Now link pointing to /game/."""
    src = _src()
    assert "/game/" in src, "no /game/ link on portal landing"
    assert "Play" in src or "Game" in src, "no Play/Game label on portal landing"


def test_portal_landing_has_studio_link_v1() -> None:
    """Landing has an Open Studio link pointing to /studio/."""
    src = _src()
    assert "/studio/" in src, "no /studio/ link on portal landing"
    assert "Studio" in src, "no Studio label on portal landing"


def test_portal_landing_has_honest_early_access_note_v1() -> None:
    """Landing is honest about being early access — and free of the dev demo CLI."""
    src = _src()
    assert "early access" in src.lower() or "alpha" in src.lower(), "no honest early-access note"
    assert "RUN_AURION_PRODUCT_DEMO" not in src, "dev demo command leaked on landing"


def test_portal_landing_has_proofs_section_v1() -> None:
    """Landing has a Proofs / Ověřitelnost section (#proofsSection)."""
    src = _src()
    assert 'id="proofsSection"' in src, "missing #proofsSection on portal landing"
    assert "Game Export Proof" in src or "game/export" in src.lower(), "missing Game Proof"
    assert "Studio Order Proof" in src or "studio" in src.lower(), "missing Studio Proof"


def test_portal_landing_links_status_without_ports_v1() -> None:
    """Landing links to /status/ but does NOT leak server ports to a player."""
    src = _src()
    assert "/status/" in src, "no Status link on portal landing"
    assert "8098" not in src and "8080" not in src, "server ports leaked on player landing"


def test_portal_landing_has_limitations_section_v1() -> None:
    """Landing has a Known Limitations / early-access section (#limitationsSection)."""
    src = _src()
    assert 'id="limitationsSection"' in src, "missing #limitationsSection on portal landing"
    assert "PvP" in src, "Known Limitations missing PvP entry"
    assert "DAO" in src, "Known Limitations missing DAO entry"
    assert "Studio" in src, "Known Limitations missing Studio entry"
    assert "Telegram" in src, "Known Limitations missing Telegram entry"


def test_portal_landing_has_proof_hub_link_v1() -> None:
    """Landing links to /status/proofs.html (Proof Hub)."""
    src = _src()
    assert "proofs.html" in src, "missing link to proofs.html"


def test_portal_proof_hub_exists_v1() -> None:
    """aurion_web/status/proofs.html exists."""
    assert (ROOT / "aurion_web" / "status" / "proofs.html").exists(), \
        "aurion_web/status/proofs.html missing"
