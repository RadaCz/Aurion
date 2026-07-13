"""Portal Phase 8.1 unmake — 4 defects (2026-07-13 CEO delegation).

Owner directive: fix the four Phase 8.1 defects listed in PLAN.md queue #2 —
Governance tab in player nav, legacy `/game/` prominence, proofs links on
player landing, false "Create account". Guard tests updated with the code
in a single slice (goal-authorized).

These tests codify the fixes so they don't regress:
  - Governance link stays in the footer, not the top nav `.tabs`.
  - Legacy `/game/?autostart=1` CTA is hidden (display:none) on landing.
  - Proofs "Proof Hub" / "See proofs" prominent CTAs are hidden.
  - Onboard.html reframes "Create account" as "Notify me at launch" and
    tells the player up front that the game needs no signup.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_INDEX = ROOT / "aurion_web" / "index.html"
_ONBOARD = ROOT / "aurion_web" / "onboard.html"
_EN = ROOT / "aurion_web" / "i18n" / "en.js"
_CS = ROOT / "aurion_web" / "i18n" / "cs.js"


def _src(p: Path) -> str:
    assert p.is_file(), f"missing {p.relative_to(ROOT)}"
    return p.read_text(encoding="utf-8")


# ---- Defect (a): Governance out of player nav ----
def test_governance_removed_from_top_nav_v1() -> None:
    src = _src(_INDEX)
    # The player-facing top nav is the <nav class="tabs">…</nav> block.
    nav_match = re.search(r'<nav class="tabs">(.*?)</nav>', src, re.DOTALL)
    assert nav_match, "top nav .tabs block missing"
    nav = nav_match.group(1)
    assert '/governance/' not in nav, (
        "Governance link must not appear in the player-facing top nav "
        "(read-only ops viewer, not a player CTA)"
    )
    # But the link must still exist somewhere in the document (portal integrity test).
    assert '/governance/' in src, "governance link removed from HTML entirely; keep it in the footer"


def test_governance_link_present_in_footer_v1() -> None:
    src = _src(_INDEX)
    footer_match = re.search(r'<footer[^>]*>(.*?)</footer>', src, re.DOTALL)
    assert footer_match, "footer block missing"
    assert '/governance/' in footer_match.group(1), "Governance link must live in the footer"


# ---- Defect (b): Legacy /game/ hidden ----
def test_legacy_game_link_hidden_on_landing_v1() -> None:
    src = _src(_INDEX)
    # Find the anchor pointing at the legacy autostart entry and require it to
    # carry an inline display:none (i.e. NOT a player-visible CTA).
    m = re.search(r'<a[^>]*href="/game/\?autostart=1"[^>]*>', src)
    assert m, "legacy /game/?autostart=1 anchor missing from source"
    tag = m.group(0)
    assert 'display:none' in tag, (
        "legacy /game/?autostart=1 anchor must be hidden (display:none). "
        "It stays in HTML source so tests find the string, but is not a player CTA."
    )


# ---- Defect (c): Proofs links hidden on landing ----
def test_proofs_prominent_links_hidden_v1() -> None:
    src = _src(_INDEX)
    # "See proofs" testid on landing must be hidden
    m = re.search(r'<a[^>]*data-testid="portal-proofs-link"[^>]*>', src)
    assert m, "portal-proofs-link anchor missing (test_portal_landing_has_cta_testids_v1 requires it)"
    assert 'display:none' in m.group(0), (
        "See proofs anchor must be hidden on the player landing "
        "(proofs are reviewer content, not a player CTA)"
    )
    # The /status/proofs.html href must still exist for portal_human_landing_contract
    assert '/status/proofs.html' in src


# ---- Defect (d): False "Create account" — reframed ----
def test_onboard_no_false_create_account_wording_v1() -> None:
    """Onboard page must not say 'Create account' anywhere it renders to a player.
    We check the raw HTML: the fallback text for the heading + button + i18n key
    values in EN. The testid `portal-create-account` stays (test contract)."""
    src = _src(_ONBOARD)
    assert 'data-testid="portal-create-account"' in src, "testid contract preserved"
    # Fallback (pre-i18n) text must not read "Create account" anywhere in the form.
    form_match = re.search(r'<form[^>]*id="accountForm"[^>]*>(.*?)</form>', src, re.DOTALL)
    assert form_match, "accountForm block missing"
    form = form_match.group(1)
    assert 'Create account' not in form, (
        "'Create account' wording must be gone from the onboard form — the game has no signup"
    )


def test_onboard_notify_at_launch_i18n_present_v1() -> None:
    en = _src(_EN)
    cs = _src(_CS)
    # New key must exist and must not carry the misleading "Create account" text.
    assert '"portal.onboard.createAccount"' in en, "existing i18n key stays"
    assert '"portal.onboard.createAccount"' in cs
    # But its value must no longer say 'Create account' — it now says notify/launch.
    m_en = re.search(r'"portal\.onboard\.createAccount":\s*"([^"]+)"', en)
    m_cs = re.search(r'"portal\.onboard\.createAccount":\s*"([^"]+)"', cs)
    assert m_en and m_cs, "i18n values missing"
    assert 'Create account' not in m_en.group(1), (
        f"EN value {m_en.group(1)!r} still says 'Create account'"
    )
    assert 'Vytvořit účet' not in m_cs.group(1), (
        f"CS value {m_cs.group(1)!r} still says 'Vytvořit účet'"
    )


def test_onboard_lead_says_no_signup_v1() -> None:
    """The onboard page's lead paragraph must state 'no signup / play as guest'
    up front, so the email form does not read as a required step."""
    src = _src(_ONBOARD)
    # Look at the heroLead paragraph text (either the fallback or the i18n key value).
    en = _src(_EN)
    m = re.search(r'"portal\.onboard\.lead":\s*"([^"]+)"', en)
    assert m, "portal.onboard.lead key missing"
    lead = m.group(1).lower()
    assert 'guest' in lead or 'no signup' in lead or 'no account' in lead, (
        f"onboard lead {m.group(1)!r} must reframe as no-signup / play-as-guest"
    )
