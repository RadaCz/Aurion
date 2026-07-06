"""Real browser DOM-click loop (v652) — automated replacement for a human first click-through.

Skips cleanly when Playwright or a Chromium build is unavailable (e.g. minimal CI), so the suite
stays green everywhere; runs the real browser assertion where a browser exists.
"""

from pathlib import Path

import pytest

pytestmark = [pytest.mark.gate]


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


def test_play_html_browser_click_loop(tmp_path: Path):
    if not _chromium_ready():
        pytest.skip("Playwright/Chromium not available")
    from tools.play_html_browser_gate_v1 import run_browser_gate
    doc = run_browser_gate(workdir=tmp_path / "stack", headless=True)
    assert doc.get("verdict") == "PLAY_HTML_BROWSER_LOOP_PASS", doc.get("failed_steps")
