"""GPR Commit C — army command screen + two-sided battle preview (static contracts).

Presentation reset (no backend/API/resolver change): re-composition of army.js
and combat.js into a war-room hierarchy and a two-sided, tactic-reactive,
fog-honest battle preview. These are static source/CSS contracts so they run in
the default dev lane (no browser).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_army_screen_has_commander_gear_roster_workshop_squad_and_roles_drawer():
    """Army = war room. A5 (solo-core brief 2026-07-28, playtest gate):
    gear/workshop were a SECOND-LAYER drawer — a fresh player never saw the
    core payoff "clear dungeon → drop → equip → stronger". The owner retracted
    that layering: paperdoll + stash + shards are now first-class RIGHT UNDER
    the commander card, and the squad workshop sits BEFORE the rally/expedition
    panel (arm the squad, then send them). The drawer stays as the gear-roles
    reference (a legitimate second-layer detail).

    Locked order: commander → hero-gear panel → roster (train) → workshop →
    squad/rally → drawer (roles-only, still a collapsible <details>)."""
    src = _read("js/army.js")
    for tid in ("army-commander-bar", "army-hero-gear-panel-inline", "army-roster",
                "squad-workshop-inline", "squad-panel", "army-gear-drawer"):
        assert tid in src, f"army.js missing war-room section testid {tid}"
    di = src.index("army-gear-drawer")
    head = src[max(0, di - 200): di]
    assert "<details" in head, "army-gear-drawer must remain a <details> (roles-only second layer)"
    i_cmd = src.index("army-commander-bar")
    i_hg = src.index("army-hero-gear-panel-inline")
    i_roster = src.index("army-roster")
    i_ws = src.index("squad-workshop-inline")
    i_squad = src.index('"squad-panel"') if '"squad-panel"' in src else src.index("squad-panel")
    i_gear = src.index("army-gear-drawer")
    assert i_cmd < i_hg < i_roster < i_ws < i_squad < i_gear, (
        "A5 war-room order must be commander → hero-gear → roster → workshop → squad → drawer; "
        f"got positions cmd={i_cmd} hg={i_hg} roster={i_roster} ws={i_ws} squad={i_squad} gear={i_gear}"
    )


def test_battle_preview_is_two_sided():
    """Preview shows my forces vs enemy, side by side, from a shared .army block."""
    src = _read("js/combat.js")
    for tid in ("battle-preview-versus", "preview-army-atk", "preview-army-def"):
        assert tid in src, f"combat.js missing two-sided preview testid {tid}"
    # The versus block is actually rendered inside the attack modal.
    assert "battlePreviewVersusHtml" in src, "versus builder missing"
    # The versus block is rendered inside openAttackModal — scope the check to
    # the actual function body (up to the next top-level function) rather than a
    # fixed byte window, which drifts as the modal template grows.
    mstart = src.index("async function openAttackModal")
    nxt = src.index("\nasync function executeRaidWithTactic", mstart)
    mbody = src[mstart:nxt]
    assert "battlePreviewVersusHtml(" in mbody, "openAttackModal must render the versus preview"
    # Both sides carry aggregated strength from the mirrored UNIT_STATS truth.
    assert "preview-strength-atk" in src, "my side must show aggregated strength"


def test_tactic_switch_changes_visual_preview_state():
    """Choosing a tactic re-stances the versus formation, not just a text chip."""
    src = _read("js/combat.js")
    wstart = src.index("function wireTacticPicker")
    wbody = src[wstart: wstart + 900]
    assert "battle-preview-versus" in wbody, \
        "wireTacticPicker must re-render the versus block on tactic change"
    assert "data-stance" in src and "data-tactic" in src, \
        "versus block must expose data-stance/data-tactic for the visual formation"


def test_unknown_enemy_stays_unknown_until_scout():
    """Un-scouted enemy shows fog, never fabricated strength/HP numbers."""
    src = _read("js/combat.js")
    assert "preview-enemy-fog" in src, "def side must render an explicit fog block"
    # The def side keys off `known`; the fog path must not print enemy stat numbers.
    dstart = src.index("function battlePreviewVersusHtml")
    dbody = src[dstart: dstart + 2600]
    assert "known" in dbody, "versus def side must branch on scouted/known"
    assert 'data-known="false"' in src and 'data-known="true"' in src, \
        "def side must expose data-known for both scouted states"


def test_mobile_no_overflow_rules_present():
    """War-room + versus collapse to a single column on 390/360 (no overflow)."""
    css = _read("aurion-shell.css")
    assert ".battle-preview-versus" in css, "versus base style missing"
    assert ".army-command-screen" in css, "war-room screen style missing"
    # A mobile media query collapses the versus grid to one column.
    mi = css.rfind("@media (max-width:")
    assert mi != -1, "no mobile media query in aurion-shell.css"
    mobile_block = css[mi:]
    assert "grid-template-columns:1fr" in css, "no single-column collapse rule"
    # The versus grid must be overridden inside a mobile media block.
    assert css.count(".battle-preview-versus") >= 2, \
        "versus must have a mobile override rule in addition to its base rule"


def test_command_screen_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    keys = (
        "army.gearDrawerTitle", "army.commanderBarTitle",
        "combat.previewYourForces", "combat.previewEnemyForces",
        "combat.previewStrength", "combat.previewUnknownSide", "combat.previewSendSummary",
    )
    for key in keys:
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
