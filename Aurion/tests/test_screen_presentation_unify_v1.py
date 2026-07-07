"""GPR Track A — one visual coherence across the 5 player screens + fixes.

Static source/CSS contracts (default dev lane, no browser). Presentation only:
no backend/API/resolver/balance/monolith change. Approved parchment
strategy-board style; faction accents (mine=steel blue, enemy=crimson).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_reports_forensic_copy_off_by_default():
    """tick/status/kind is debug/forensic — banned from the player layer unless a
    dev flag is explicitly on (TCF: no forensic language in player copy)."""
    src = _read("js/reports.js")
    assert "forensicDevMode" in src, "reports must gate forensic proof behind a dev flag"
    idx = src.index("const proof=")
    seg = src[idx:idx + 300]
    assert "forensicDevMode(" in seg, "the tick/status/kind proof must be dev-flag gated"
    # The flag defaults OFF (reads a localStorage opt-in, not on by default).
    fi = src.index("function forensicDevMode")
    fbody = src[fi:fi + 420]
    assert "devForensics" in fbody and 'getItem' in fbody, "dev flag must be an explicit opt-in"


def test_opening_raid_closes_tile_panel_single_modal():
    """Opening the raid modal dismisses the tile/game panel — one modal on top."""
    src = _read("js/combat.js")
    mstart = src.index("async function openAttackModal")
    body = src[mstart:mstart + 600]
    assert "closeGameModal" in body, "openAttackModal must close the game/tile modal first"


def test_modal_z_layers_are_a_clean_scale():
    """Exactly one raid modal above the tile panel via a sane z-scale (not a magic
    8700 fighting a 100)."""
    css = _read("aurion-shell.css")
    assert "--z-modal" in css and "--z-scrim" in css, "modal z-scale tokens missing"
    # combat overlay must resolve above the game modal through the token, in the
    # canonical shell stylesheet (loads last, so it wins).
    ci = css.index(".combat-modal-overlay")
    seg = css[ci:ci + 160]
    assert "z-index:var(--z-modal)" in seg.replace(" ", ""), "combat overlay must use the z-modal token"


def test_empty_phase_chip_hidden_when_blank():
    """No empty 'approach:' style labels — a blank phase renders nothing."""
    src = _read("js/combat.js")
    fi = src.index("function replayPhaseLabel")
    body = src[fi:fi + 200]
    assert 'return""' in body.replace(" ", "") or "return ''" in body, \
        "replayPhaseLabel must return empty (not a bare colon label) for a blank phase"


def test_faction_accent_tokens_shared_across_screens():
    """One faction vocabulary: mine=steel blue, enemy=crimson, defined once."""
    css = _read("aurion-shell.css")
    assert "--side-mine" in css and "--side-enemy" in css, "faction accent tokens missing"


def test_map_is_a_stylized_grid_not_bare_squares():
    """Map tiles are a stylized parchment/board grid with faction tint, not flat
    colored squares (style, not data)."""
    css = _read("aurion-shell.css")
    assert ".map-tile" in css, "map tile base style missing"
    # Owned (mine) and enemy tiles carry the faction accent.
    assert ".map-tile-owned" in css, "owned/mine tile styling missing"
    assert "var(--side-mine)" in css, "mine tiles must use the faction token"


def test_empty_village_slot_not_dead():
    """Empty build slots read as buildable parchment plots, not dead grey."""
    css = _read("aurion-shell.css")
    assert ".field-art-empty" in css, "empty field-slot treatment missing"


def test_mobile_no_overflow_rules_for_map_and_reports():
    """390/360: map grid and report feed clamp to width, no horizontal overflow."""
    css = _read("aurion-shell.css")
    mi = css.rfind("@media (max-width:")
    assert mi != -1
    assert ".report-feed-card" in css, "report feed styling missing"
    # a single-origin no-overflow guard for the unified screens
    assert "overflow-x:hidden" in css.replace(" ", "") or "max-width:100%" in css.replace(" ", ""), \
        "no mobile width clamp present"
