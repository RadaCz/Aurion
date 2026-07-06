"""Open Beta browser gate — Playwright P1–P6 + v690 surfaces (ROADMAP_OPEN_BETA_PLAYTEST.md)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.gate]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _chromium_ready() -> bool:
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return False
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            b.close()
        return True
    except Exception:
        return False


def test_open_beta_browser_gate_static_wiring():
    from tools.open_beta_browser_gate_v1 import run_open_beta_browser_gate

    assert callable(run_open_beta_browser_gate)
    gate_src = (ROOT / "tools" / "open_beta_browser_gate_v1.py").read_text(encoding="utf-8")
    assert "OPEN_BETA_BROWSER_PASS" in gate_src
    assert "open_beta_browser_v1" in gate_src
    assert "v691_kingdom_hub" in gate_src
    assert "v692_taskmaster_dock" in gate_src
    assert "v693_build_queue_dock" in gate_src
    html = (WEB / "play.html").read_text(encoding="utf-8")
    assert "dungeon_hub.js" in html
    for testid in (
        "kingdom-hub",
        "nav-kingdom-btn",
        "dungeon-hub",
        "alliance-hub",
        "season-hub",
        "hero-paper-doll",
        "rally-hub-panel",
        "market-modal",
        "dungeon-key-hud",
    ):
        bundle = _bundle_has_testid(testid)
        assert bundle, f"missing testid reference for {testid}"


def _bundle_has_testid(testid: str) -> bool:
    js_dir = WEB / "js"
    for p in js_dir.glob("*.js"):
        if f'"{testid}"' in p.read_text(encoding="utf-8") or f"'{testid}'" in p.read_text(encoding="utf-8"):
            return True
        if f"testid={testid}" in p.read_text(encoding="utf-8"):
            return True
        if f'dataset.testid="{testid}"' in p.read_text(encoding="utf-8"):
            return True
    return False


def test_open_beta_browser_passes(tmp_path: Path):
    if not _chromium_ready():
        pytest.skip("Playwright/Chromium not available")
    from tools.open_beta_browser_gate_v1 import run_open_beta_browser_gate

    doc = run_open_beta_browser_gate(workdir=tmp_path / "stack", headless=True)
    assert doc.get("verdict") == "OPEN_BETA_BROWSER_PASS", doc.get("failed_steps")
