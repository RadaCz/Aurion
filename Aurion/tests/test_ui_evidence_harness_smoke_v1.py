"""Smoke test for tools/ui_evidence_v1.UIEvidence — the Round-6 harness.

Requires the preview stack running on :8099 (started by
`serve_and_smoke` or the AURION.cmd play flow). If it's not up, the test
skips rather than starting one — pytest workers shouldn't fight over a
port. Local CLI equivalent: `python -m tools.ui_evidence_v1 --smoke`
which starts+stops the preview itself.

Asserts:
- Harness imports cleanly (playwright + chromium installed)
- loads play.html, screenshots the HUD strip
- screenshot file is >10 kB (validates real rendering happened)
- no page-error events in console

If this smoke passes, every other Round-6 slice can rely on the harness
for evidence.
"""

from __future__ import annotations

from pathlib import Path
import http.client

import pytest


def _preview_up() -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 8099, timeout=2)
        try:
            conn.request("GET", "/api/health")
            return conn.getresponse().status == 200
        finally:
            conn.close()
    except (OSError, http.client.HTTPException):
        return False


@pytest.mark.xdist_group(name="ui_harness")
def test_ui_evidence_smoke_v1(ui_harness_base_url) -> None:
    """Round-7 KROK 0: uses per-test ephemeral server (no dependency on
    shared preview at :8099). Fixture defined in tests/conftest.py."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="_smoke_pytest", base_url=ui_harness_base_url, headless=True) as ev:
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=1200)
        path = ev.screenshot("hud", clip={"x": 0, "y": 0, "width": 1280, "height": 60})
        assert path.exists(), f"screenshot file not written: {path}"
        size = path.stat().st_size
        assert size > 10_000, f"HUD screenshot suspiciously small: {size} bytes — did the page render?"
        page_errors = [e for e in ev.console_errors if e.startswith("pageerror:")]
        assert not page_errors, f"page errors: {page_errors[:3]}"


def test_ui_evidence_module_imports_v1() -> None:
    """Even when preview is down, the module must import — used by other
    tests that construct-but-don't-run the harness."""
    from tools import ui_evidence_v1  # noqa: F401
    assert hasattr(ui_evidence_v1, "UIEvidence")
    assert hasattr(ui_evidence_v1, "HarnessDown")
    assert hasattr(ui_evidence_v1, "VIEWPORT_PRESETS")


def test_reports_ui_review_gitignored_v1() -> None:
    """Round-6 rule: screenshots go under reports/ui_review/ and must be
    gitignored so we don't bloat history with playtest images."""
    repo = Path(__file__).resolve().parents[1]
    gi = (repo / ".gitignore").read_text(encoding="utf-8")
    assert "reports/**/*.png" in gi, (
        ".gitignore no longer covers reports/**/*.png — Round-6 harness output "
        "would leak into commits. Restore the rule."
    )
