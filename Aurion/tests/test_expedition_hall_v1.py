"""Surface: Expedition D&D adventure — a reachable screen + nav entry.

The backend (pve_expedition_mvp_v1 / expedition_content_loader + dd_expeditions_v1
content) and the scene renderer already exist; this slice makes them reachable
from the nav via an Expedition Hall that drives the existing send -> travel ->
start -> choose -> claim flow. Wiring/presentation only. Static contracts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_nav_has_expedition_entry():
    html = _read("play.html")
    # Expedition is a panel in the persistent frame (data-tab), not a fullscreen modal.
    assert 'data-tab="expedition"' in html, "nav missing an Expedition entry point"
    assert 'id="navExpeditionBtn"' in html


def test_nav_click_opens_expedition_panel():
    app = _read("js/app.js")
    # switchTab routes the expedition tab to a panel render (not a modal).
    assert "renderExpeditionPanel" in app, "app.js must render the expedition panel"
    exp = _read("js/expedition.js")
    assert "function renderExpeditionPanel" in exp
    assert "openGameModal" not in exp.split("function renderExpeditionPanel")[1].split("window.renderExpeditionPanel")[0]


def test_hall_exists_and_drives_existing_flow():
    exp = _read("js/expedition.js")
    assert "function openExpeditionHallModal" in exp
    assert "window.openExpeditionHallModal=openExpeditionHallModal" in exp.replace(" ", "")
    # The hall reuses the real state machine + actions, it does not reimplement them.
    assert "heroExpeditionState(" in exp
    for fn in ("doExpeditionSend", "doExpeditionStart", "openActiveExpeditionModal"):
        assert fn in exp, f"hall must reuse {fn}"


def test_dnd_scene_renderer_preserved():
    """The node->text->choices->outcome renderer stays the truth surface."""
    exp = _read("js/expedition.js")
    assert "openExpeditionModalFromDetail" in exp
    assert "expedition-scene-text" in exp and "expedition-choice" in exp


def test_no_forensic_copy_in_expedition():
    exp = _read("js/expedition.js")
    # no raw tick/status/kind forensic strings in player copy
    assert "tick ${" not in exp
    assert "report-meta" not in exp


def test_expedition_hall_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("tab.expedition", "expedition.hallTitle", "expedition.hallLead",
                "expedition.hallReward", "expedition.hallDormant"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_expedition_hall_css_present():
    css = _read("aurion-shell.css")
    assert ".expedition-hall" in css
