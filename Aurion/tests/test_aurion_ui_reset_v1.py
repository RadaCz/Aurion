"""Aurion UI reset v691 — aurion-shell layout + preserved JS hooks."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

REQUIRED_IDS = (
    "view",
    "tabs",
    "topRow",
    "resbar",
    "gameShell",
    "primaryScene",
    "activityRail",
    "attentionRail",
    "firstDayChecklist",
    "onboardOverlay",
    "onboardBanner",
    "chromeFab",
    "aurionApp",
    "aurionHud",
    "aurionStage",
    "aurionDock",
)

REQUIRED_TESTIDS = (
    "onboard-banner",
    "onboard-overlay",
    "first-day-checklist",
    "rail-toggle-queue",
    "rail-toggle-inspector",
    "inspector-panel-body",
    "reports-new-badge",
)


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_play_html_shell_structure():
    html = _read("play.html")
    assert "aurion-shell.css" in html
    assert "play.css" in html
    assert "play-premium.css" in html
    assert "play-uix.css" in html
    assert "play-travian.css" in html
    assert 'id="aurionApp"' in html
    assert 'id="aurionStage"' in html or 'class="aurion-stage"' in html
    assert 'id="aurionDock"' in html or 'class="aurion-dock"' in html
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    versioned_assets = [line for line in html.splitlines() if "?v=" in line and ("<script " in line or "<link " in line)]
    assert versioned_assets
    assert all(f"?v={version}" in line for line in versioned_assets)
    assert 'data-modal="quests"' in html
    assert 'data-tab="army"' in html


def test_required_hook_ids_preserved():
    html = _read("play.html")
    for hook_id in REQUIRED_IDS:
        assert f'id="{hook_id}"' in html, f"missing #{hook_id}"
    for tid in REQUIRED_TESTIDS:
        assert f'data-testid="{tid}"' in html, f"missing data-testid={tid}"


def test_travian_shell_css_contracts():
    shell = _read("aurion-shell.css")
    scene = _read("play-scene.css")
    travian = _read("play-travian.css")
    assert "body.game-play" in shell
    assert "village-scene-full" in scene or "village-scene-full" in travian
    assert "body.game-play #activityRail" in travian
    assert "display:none!important" in travian
    assert "game-modal-box" in travian
    assert "travian-scene-scaled" in travian
    assert "reports-feed" in travian


def test_version_v691():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "v708"
    assert "v708" in _read("play.html")
    assert (ROOT / "AURION_VERSION_V708.txt").is_file()
