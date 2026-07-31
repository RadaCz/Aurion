"""Golden-loop browser gate — Playwright walk Village/Army/Map + locale CS/EN."""

from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.gate,
    # Owner call 2026-07-30: even though the module imports playwright
    # (which conftest auto-detects as heavy), the auto-marker fires only
    # after collection; explicit marker guarantees serialization on any
    # xdist configuration including future changes to the detector list.
    # Without it, this test hit a Windows file-lock race under -n auto
    # loadgroup where the module's own tick loop + api server + browser
    # driver all touched players.json in the same tempdir workdir.
    pytest.mark.xdist_group(name="heavy_io"),
]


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


def test_golden_loop_browser_gate_static_wiring():
    from tools.golden_loop_browser_gate_v1 import run_golden_loop_browser_gate

    assert callable(run_golden_loop_browser_gate)
    html = (Path(__file__).resolve().parents[1] / "aurion_web" / "play.html").read_text(encoding="utf-8")
    assert 'data-tab="army"' in html
    assert "play-uix.css" in html
    assert 'data-testid="attention-primary-cta"' in (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "shell_rails.js").read_text(encoding="utf-8")
    world = (Path(__file__).resolve().parents[1] / "aurion_web" / "js" / "world.js").read_text(encoding="utf-8")
    assert 'dataset.testid="map-loaded"' in world
    assert 'data-testid="map-faction-badge"' in world
    assert 'data-testid="map-dungeon-key-hint"' in world
    gate = (Path(__file__).resolve().parents[1] / "tools" / "golden_loop_browser_gate_v1.py").read_text(encoding="utf-8")
    assert "locale_en_only" in gate
    assert "localeSwitch" in html   # C7.2 KROK A: EN default + real EN|CS switcher


def test_golden_loop_browser_passes(tmp_path: Path):
    if not _chromium_ready():
        pytest.skip("Playwright/Chromium not available")
    from tools.golden_loop_browser_gate_v1 import run_golden_loop_browser_gate

    doc = run_golden_loop_browser_gate(workdir=tmp_path / "stack", headless=True)
    assert doc.get("verdict") == "GOLDEN_LOOP_BROWSER_PASS", doc.get("failed_steps")
