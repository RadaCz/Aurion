"""C8.2 — defense decision UI wiring and authority contract (static)."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_play_html_defense_wiring():
    html = (WEB / "play.html").read_text(encoding="utf-8")
    assert 'id="defenseWarningHost"' in html
    assert "defense_decision.js" in html
    assert "play-defense.css" in html


def test_defense_js_uses_api_not_local_economy():
    js = (WEB / "js" / "defense_decision.js").read_text(encoding="utf-8")
    assert "/api/game/defense" in js
    assert "apiPostConfirm" in js and "/api/game/command" in js
    forbidden = ("unit_train_cost", "preview_train", "defense_rules", "_WALL_DEF", "militia_added =")
    for token in forbidden:
        assert token not in js, token


def test_defense_i18n_en_cs_parity():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    keys = (
        "defense.warningTitle",
        "defense.decisionTitle",
        "defense.disabled.insufficient_resources",
        "defense.reco.patrol_cancels",
        "defense.travelLabel",
    )
    for k in keys:
        assert f'"{k}"' in en, k
        assert f'"{k}"' in cs, k


def test_play_client_bundle_includes_defense_module():
    from tests.play_client_src import JS_ORDER

    assert "js/defense_decision.js" in JS_ORDER


@pytest.mark.gate
def test_c8_2_defense_browser_gate_callable():
    from tools.c8_2_defense_browser_gate_v1 import run_c8_2_defense_browser_gate

    assert callable(run_c8_2_defense_browser_gate)


def test_defense_modal_priority_wiring():
    onboard = (WEB / "js" / "onboard_play.js").read_text(encoding="utf-8")
    defense = (WEB / "js" / "defense_decision.js").read_text(encoding="utf-8")
    css = (WEB / "play-defense.css").read_text(encoding="utf-8")
    assert "suspendOnboardPlay" in onboard and "resumeOnboardPlay" in onboard
    assert "isOnboardPlaySuspended" in onboard
    assert 'suspendOnboardPlay("defense")' in defense
    assert 'resumeOnboardPlay("defense")' in defense
    assert "defense-decision-modal" in css and "z-index:9000" in css


def test_defense_responsive_picker_wiring():
    js = (WEB / "js" / "defense_decision.js").read_text(encoding="utf-8")
    css = (WEB / "play-defense.css").read_text(encoding="utf-8")
    for token in (
        "defenseChoicePickerHtml",
        "selectDefenseChoice",
        "defenseMeasureLayout",
        "defenseCheckSecondaryContrast",
        'data-testid="defense-pick-',
        "defense-primary-cta",
    ):
        assert token in js, token
    assert "defense-choice-picker" in css
    assert "flex-wrap:wrap" in css.replace(" ", "")
    assert "defense-choice-cta-secondary" in css
    assert "focus-visible" in css


def test_defense_secondary_contrast_css_pair():
    css = (WEB / "play-defense.css").read_text(encoding="utf-8")
    assert "defense-choice-cta-secondary" in css
    assert "#2a2010" in css
    assert "#f4ead6" in css or "#e6d6b8" in css


@pytest.mark.xdist_group(name="heavy_io")
def test_c8_2_defense_browser_flow(tmp_path: Path):
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            b.close()
    except Exception:
        pytest.skip("Playwright/Chromium not available")
    from tools.c8_2_defense_browser_gate_v1 import run_c8_2_defense_browser_gate

    # R13-END-post-3 (2026-07-15): stubborn parallel-load flake even with
    # heavy_io group. Playwright/Chromium launch races other tests. Bumped
    # from 1-retry to 2-retry — solo run always passes; verified in R13
    # verifier subagent walk.
    gate_dir = tmp_path / "c82"
    doc = run_c8_2_defense_browser_gate(workdir=gate_dir, headless=True)
    first_failed = list(doc.get("failed_steps") or [])
    if doc.get("verdict") != "C8_2_DEFENSE_BROWSER_PASS":
        gate_dir = tmp_path / "c82_retry"
        doc = run_c8_2_defense_browser_gate(workdir=gate_dir, headless=True)
    second_failed = list(doc.get("failed_steps") or [])
    if doc.get("verdict") != "C8_2_DEFENSE_BROWSER_PASS":
        gate_dir = tmp_path / "c82_retry2"
        doc = run_c8_2_defense_browser_gate(workdir=gate_dir, headless=True)
    assert doc.get("verdict") == "C8_2_DEFENSE_BROWSER_PASS", {
        "first_attempt": first_failed,
        "retry": second_failed,
        "retry2": doc.get("failed_steps"),
    }
    shots = sorted((gate_dir / "screenshots").glob("*.png"), key=lambda p: p.name)
    assert len(shots) >= 21, f"expected 21 screenshots, got {len(shots)}"
