"""Surface: Research tree — a reachable screen + nav entry, cross-linked to
expeditions (the master loop).

Backend (research_surface_v1 / research_books + research_tree_enhanced_v1
content) and the tree renderer (renderResearchPanel) already exist; this slice
adds a nav entry and a Research Hall that renders the existing tree and makes the
expedition<->research loop visible. Wiring/presentation only. Static contracts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_nav_has_research_entry():
    html = _read("play.html")
    # Research is a panel in the persistent frame (data-tab), not a fullscreen modal.
    assert 'data-tab="research"' in html
    assert 'id="navResearchBtn"' in html


def test_nav_click_opens_research_panel():
    app = _read("js/app.js")
    assert "renderResearchPanelPage" in app, "app.js must render the research panel"
    res = _read("js/research.js")
    assert "function renderResearchPanelPage" in res


def test_hall_exists_and_reuses_tree_renderer():
    res = _read("js/research.js")
    assert "function openResearchHallModal" in res
    assert "window.openResearchHallModal=openResearchHallModal" in res.replace(" ", "")
    # reuses the existing tree renderer, does not reimplement it
    assert "renderResearchPanel(" in res


def test_expedition_research_loop_is_surfaced():
    """The master loop is made visible: research hall cross-links expeditions."""
    res = _read("js/research.js")
    assert "research-loop" in res, "research hall must show the expedition<->research loop"
    assert "openExpeditionHallModal" in res, "research hall must cross-link the expedition hall"


def test_no_forensic_copy_in_research():
    res = _read("js/research.js")
    assert "tick ${" not in res and "report-meta" not in res


def test_research_hall_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("tab.research", "research.hallTitle", "research.loopLine", "research.openExpeditions"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_research_hall_css_present():
    css = _read("aurion-shell.css")
    assert ".research-hall" in css and ".research-loop" in css
