"""Bottom nav reduced to five primary entries (UI audit P0 #4, verdicts 18-22).

Travian core flow needs Village | Map | Army | Reports + one More entry; Quests,
Market, Expedition, Research and Kingdom move into a More menu INSIDE #tabs (the
click delegation in app.js is bound to #tabs, and the surfacing guard tests
test_expedition_hall_v1/test_research_hall_v1 keep locking the buttons' existence
— the entries stay reachable, only their prominence drops). Static contracts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _nav_zones() -> tuple[str, str]:
    """Return (primary_zone, more_menu_zone) of the bottom nav markup."""
    html = _read("play.html")
    start = html.index('id="tabs"')
    menu_start = html.index('id="navMoreMenu"')
    menu_end = html.index("<!-- /navMoreMenu -->")
    assert start < menu_start < menu_end, "More menu must live inside the #tabs block"
    return html[start:menu_start], html[menu_start:menu_end]


def test_primary_nav_is_five_entries():
    primary, _menu = _nav_zones()
    for tab in ("village", "map", "army", "reports"):
        assert f'data-tab="{tab}"' in primary, f"primary nav missing {tab}"
    assert primary.count("data-tab=") == 4, "exactly four data-tab entries stay primary"
    assert 'id="navMoreBtn"' in primary and 'data-testid="nav-more-btn"' in primary
    assert "data-modal=" not in primary, "modal entries must move into the More menu"


def test_secondary_entries_live_in_more_menu():
    _primary, menu = _nav_zones()
    for bid in ("navQuestsBtn", "navMarketBtn", "navExpeditionBtn", "navResearchBtn", "navKingdomBtn"):
        assert f'id="{bid}"' in menu, f"{bid} must live in the More menu"
    assert "hidden" in menu.split(">", 1)[0], "More menu starts closed (hidden attribute)"


def test_more_button_is_accessible_toggle():
    primary, _menu = _nav_zones()
    btn = primary[primary.index('id="navMoreBtn"') - 200:]
    assert 'aria-haspopup="true"' in btn
    assert 'aria-expanded="false"' in btn
    assert "<button" in primary[primary.index('id="navMoreBtn"') - 200:primary.index('id="navMoreBtn"')]


def test_nav_more_module_wired():
    html = _read("play.html")
    assert "js/nav_more.js" in html, "nav_more.js must be loaded by play.html"
    js = _read("js/nav_more.js")
    assert "addEventListener" in js and "onclick=" not in js
    assert '"Escape"' in js or "'Escape'" in js, "ESC must close the More menu"
    assert "aria-expanded" in js, "toggle must keep aria-expanded in sync"


def test_more_badge_mirrors_quest_badge():
    # qBadge sits inside the (closed) More menu — the More button must carry the count.
    js = _read("js/nav_more.js")
    assert "navMoreSyncBadge" in js and "moreBadge" in js
    quests = _read("js/quests.js")
    assert "navMoreSyncBadge" in quests, "refreshQuestBadge must sync the More badge"


def test_more_i18n_key_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    assert '"tab.more"' in en and '"tab.more"' in cs
