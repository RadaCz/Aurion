"""Slice 3 — research + expedition demoted from fullscreen modals to panels in
the persistent frame (topbar + Active Orders stay visible). Modals remain only
for confirm / report detail / battle replay / reward claim.

Static source/wiring contracts (aurion_web/ only).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, name: str) -> str:
    i = src.index("function " + name)
    # crude but sufficient: from the def to the next top-level "window." export
    tail = src[i:]
    end = tail.find("\nwindow.")
    return tail if end == -1 else tail[:end]


def test_research_and_expedition_render_into_view_not_modal():
    exp = _read("js/expedition.js")
    res = _read("js/research.js")
    assert "function renderExpeditionPanel" in exp
    assert "function renderResearchPanelPage" in res
    # panel renderers write to #view and must NOT open a fullscreen game modal
    assert '$("#view")' in _fn_body(exp, "renderExpeditionPanel")
    assert '$("#view")' in _fn_body(res, "renderResearchPanelPage")
    assert "openGameModal" not in _fn_body(exp, "renderExpeditionPanel")
    assert "openGameModal" not in _fn_body(res, "renderResearchPanelPage")


def test_nav_uses_data_tab_for_both():
    html = _read("play.html")
    assert 'data-tab="research"' in html and 'data-tab="expedition"' in html
    assert 'data-modal="research"' not in html and 'data-modal="expedition"' not in html


def test_switchtab_dispatches_the_panels():
    app = _read("js/app.js")
    assert 'name==="research"' in app.replace(" ", "").replace("'", '"')
    assert 'name==="expedition"' in app.replace(" ", "").replace("'", '"')
    assert "renderResearchPanelPage" in app and "renderExpeditionPanel" in app


def test_allowed_modals_still_modal():
    # battle replay + reward/report detail interactions stay as focused overlays
    combat = _read("js/combat.js")
    reports = _read("js/reports.js")
    assert "openGameModal" in reports or "openReportsModal" in reports
    assert "replay" in combat.lower()
