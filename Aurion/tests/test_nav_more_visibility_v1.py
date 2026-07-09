"""More menu respects suppress_ui / ui_hide (reviewer P0 #4).

The More menu made every secondary system reachable — including systems the
game explicitly suppresses for the current act (content_arc.suppress_ui:
Act 1 suppresses market/alliance/season_meta) or hides for the vertical slice
(vertical_slice.ui_hide.research via the existing vsUiHidden helper). The nav
must respect the same flags the rails already respect: Market hides on
"market", Kingdom hides on "alliance", Research hides via vsUiHidden. Buttons
stay in the DOM (surfacing guards assert existence) — visibility only.
Static contracts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_visibility_helper_exists_and_runs_on_refresh():
    src = _read("js/nav_more.js")
    assert "navMoreApplyVisibility" in src, "need a visibility pass for the More menu"
    # runs on every status refresh via the badge-sync hook quests.js already calls
    sync = src.split("function navMoreSyncBadge")[1]
    assert "navMoreApplyVisibility" in sync, "visibility must re-apply on refresh"


def test_market_and_kingdom_respect_content_arc():
    src = _read("js/nav_more.js")
    fn = src.split("function navMoreApplyVisibility")[1]
    assert "content_arc" in fn and "suppress_ui" in fn
    assert "navMarketBtn" in fn and '"market"' in fn
    assert "navKingdomBtn" in fn and '"alliance"' in fn


def test_research_respects_vertical_slice_ui_hide():
    src = _read("js/nav_more.js")
    fn = src.split("function navMoreApplyVisibility")[1]
    assert "vsUiHidden" in fn and "navResearchBtn" in fn, \
        "research visibility must reuse the existing vsUiHidden rule"


def test_buttons_stay_in_dom():
    # Hiding is display-only: the surfacing guards (expedition/research hall)
    # assert the buttons EXIST in play.html — the nav must not remove them.
    html = _read("play.html")
    for bid in ("navMarketBtn", "navKingdomBtn", "navResearchBtn"):
        assert f'id="{bid}"' in html
    src = _read("js/nav_more.js")
    fn = src.split("function navMoreApplyVisibility")[1]
    assert ".remove()" not in fn and "removeChild" not in fn
