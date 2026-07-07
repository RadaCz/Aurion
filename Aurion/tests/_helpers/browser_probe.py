"""Chromium availability probe for Playwright E2E tests.

pytest.importorskip only checks the Playwright PACKAGE. The browser BINARY can
still be missing (a fresh env without `playwright install chromium`), which
surfaces as a launch-time error, not an import error — so importorskip lets the
test through and it then hard-fails on launch.

This probe distinguishes the missing-browser case (skip with a precise reason)
from a real runtime failure (re-raised, never skipped).
"""

from __future__ import annotations

from typing import Tuple


def chromium_ready() -> Tuple[bool, str]:
    """Return (ready, reason). reason is '' when ready.

    A missing package or missing browser binary -> (False, precise reason).
    Any other launch error is re-raised (a real failure must not be masked).
    """
    try:
        from playwright.sync_api import Error as PlaywrightError, sync_playwright
    except ImportError as e:  # package genuinely not installed
        return False, f"Playwright package not installed: {e}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            browser.close()
        return True, ""
    except PlaywrightError as e:
        msg = str(e)
        if "Executable doesn't exist" in msg or "playwright install" in msg.lower():
            return False, ("Playwright Chromium browser not installed "
                           "(run: python -m playwright install chromium)")
        raise
