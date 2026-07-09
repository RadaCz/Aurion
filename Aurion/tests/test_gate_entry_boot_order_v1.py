"""Browser gates must handle the F20 entry funnel (first Playwright run on
this machine surfaced it: all three gates hung on the entry overlay because
they predate it — boot never reached the resource HUD, every step failed).

The entry funnel (entry_flow.js, [data-testid="entry-skip"]) blocks boot until
skipped/completed. Both copies of _ensure_village_or_spawn must click it.
Static contracts (the live proof is the gates themselves under --run-ui).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.gate]

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_play_html_gate_skips_entry_funnel():
    src = _read("tools/play_html_browser_gate_v1.py")
    fn = src.split("def _ensure_village_or_spawn")[1]
    fn = fn[:fn.index("\ndef ")]
    assert "entry-skip" in fn, "boot helper must click the entry funnel skip"


def test_golden_loop_gate_skips_entry_funnel():
    src = _read("tools/golden_loop_browser_gate_v1.py")
    fn = src.split("def _ensure_village_or_spawn")[1]
    fn = fn[:fn.index("\ndef ")]
    assert "entry-skip" in fn, "boot helper must click the entry funnel skip"


def test_open_beta_gate_reuses_shared_boot_helper():
    src = _read("tools/open_beta_browser_gate_v1.py")
    assert "_ensure_village_or_spawn" in src, "open beta gate must reuse the shared boot helper"


def _first_call_order(src: str) -> tuple[int, int]:
    """(index of first boot-helper CALL, index of first res-wood wait) after goto."""
    start = src.index('page.goto(f"{base}/play.html"')
    body = src[start:]
    ensure = body.index("_ensure_village_or_spawn(page)")
    hud = body.index("res-wood")
    return ensure, hud


def test_boot_helper_runs_before_hud_wait_in_all_gates():
    # The second half of the original failure: every gate waited for the
    # resource HUD BEFORE unblocking boot, so the wait always timed out.
    for tool in ("tools/play_html_browser_gate_v1.py",
                 "tools/golden_loop_browser_gate_v1.py",
                 "tools/open_beta_browser_gate_v1.py"):
        ensure, hud = _first_call_order(_read(tool))
        assert ensure < hud, f"{tool}: boot helper must run before the first HUD wait"
