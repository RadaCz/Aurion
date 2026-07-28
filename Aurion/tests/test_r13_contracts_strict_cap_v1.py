"""Round-14 BLOK D — strict-cap guard tests for R13 numeric contracts.

The R13 perceived-latency stack promises three hard caps to the player:
  1. **Poll after tick**: the client status poll must fire within
     (POLL_TICK_MS_FALLBACK + POLL_TICK_ALIGN_BUFFER_MS)ms of every
     estimated tick — 3200ms hard ceiling, 200ms typical target.
  2. **Interp snap direction**: the reconcile branch in
     resource_interp_v1 can only pull the displayed value DOWNWARD to
     server truth; it must never spontaneously jump the displayed
     value downward by more than one animated increment (owner rule:
     "no visible loss caused by our own interpolation being ahead of
     truth", vice versa "no janky 100→105→100→103").
  3. **Optimistic ack latency**: any wrapPendingAck-wrapped button
     must set data-pending="true" within 200ms of click (owner
     target for R12-C1 and R13-C1..C5).

These tests read the constants from the shipped JS source directly
(not from copies) so any silent tightening / loosening of the R13
contracts trips the test. This is the guard against later slices
degrading smoothness without owner noticing (owner rule: "balance
numbers not to be changed silently"; these are perceived-quality
constants which behave the same way).
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
POLL_JS = ROOT / "aurion_web" / "js" / "poll_scheduler_v1.js"
INTERP_JS = ROOT / "aurion_web" / "js" / "resource_interp_v1.js"
PENDING_ACK_JS = ROOT / "aurion_web" / "js" / "pending_ack.js"


def _read_constant(js_path: Path, name: str) -> int:
    """Extract `const NAME = <int>;` from a JS module. Fails loudly
    with a fixture-shaped error if the constant is missing or the
    value drifted from an int (which would itself be a contract change)."""
    text = js_path.read_text(encoding="utf-8")
    m = re.search(rf"\bconst\s+{re.escape(name)}\s*=\s*(-?\d+)\b", text)
    assert m, f"R14-D FIXTURE FAIL: {js_path.name} missing const {name}"
    return int(m.group(1))


def test_r13_b_poll_ceiling_matches_owner_target_v1() -> None:
    """R13-B contract: poll fires at most (tick_ms + buffer_ms) after
    the previous tick. Owner target ≤1 tick + ~200ms → 3200ms.

    Guard: if either constant is bumped by a future slice, this test
    fails so the owner sees the smoothness regression before ship."""
    tick_ms = _read_constant(POLL_JS, "POLL_TICK_MS_FALLBACK")
    buffer_ms = _read_constant(POLL_JS, "POLL_TICK_ALIGN_BUFFER_MS")
    ceiling = tick_ms + buffer_ms
    # Owner rule: <=1 tick + ~200ms. Allow the buffer to be up to
    # 250ms (small drift for engineering headroom), but not above.
    # A1 (solo-core brief 2026-07-28): owner re-set the default tempo — active
    # tick 3-4s -> 1.5s ("Zrychli tick (3-4 s -> ~1-1,5 s) jako vychozi").
    assert tick_ms == 1500, (
        f"R14-D FAIL: POLL_TICK_MS_FALLBACK={tick_ms}, expected 1500 "
        f"(engine tick, owner-stated in the A1 tempo brief). Do not change without "
        f"owner sign-off — every wrapPendingAck ceiling and interp cap anchors to this."
    )
    assert 100 <= buffer_ms <= 250, (
        f"R14-D FAIL: POLL_TICK_ALIGN_BUFFER_MS={buffer_ms} out of range "
        f"[100, 250]ms. Owner target was ~200ms; drift beyond this is a "
        f"visible-latency regression."
    )
    assert ceiling <= 1750, (
        f"R14-D FAIL: total poll ceiling ({ceiling}ms) exceeds R13-B owner "
        f"contract of <=1 tick + ~200ms. Poll timings have silently degraded."
    )


def test_r13_a_interp_tick_ms_matches_engine_v1() -> None:
    """R13-A contract: interp module reads TICK_MS from JS constant
    (owner-stated 3000ms). Must match POLL_TICK_MS_FALLBACK so both
    subsystems agree on tick length."""
    interp_tick = _read_constant(INTERP_JS, "RESOURCE_INTERP_TICK_MS")
    poll_tick = _read_constant(POLL_JS, "POLL_TICK_MS_FALLBACK")
    assert interp_tick == poll_tick, (
        f"R14-D FAIL: interp tick ({interp_tick}) != poll tick ({poll_tick}). "
        f"The two subsystems disagreeing on tick length causes visible drift — "
        f"interp animates for one duration, poll fires at another, HUD ends "
        f"up out of sync mid-tick."
    )
    assert interp_tick == 1500, (
        f"R14-D FAIL: RESOURCE_INTERP_TICK_MS={interp_tick}, expected 1500 (A1 tempo)."
    )


def test_r13_c_pending_ack_wrapper_exists_and_pattern_shipped_v1() -> None:
    """R13-C contract: wrapPendingAck helper is defined and rolled out
    to every action surface. Guard against a future refactor silently
    stripping it (regression to the 6000ms invisible-click era)."""
    ack_src = PENDING_ACK_JS.read_text(encoding="utf-8")
    assert "async function wrapPendingAck" in ack_src, (
        "R14-D FAIL: wrapPendingAck function definition missing from pending_ack.js"
    )
    assert 'setAttribute("data-pending"' in ack_src, (
        "R14-D FAIL: wrapPendingAck no longer sets data-pending — the CSS "
        "spinner + disabled state relies on this attribute for the ack visual."
    )
    # Check the rollout coverage — each of the 5 R13-C1..C5 surfaces
    # + the R12-C1 attack-modal-confirm must still wrap via wrapPendingAck.
    surfaces = {
        "expedition-send-btn": ROOT / "aurion_web" / "js" / "expedition.js",
        "expedition-start-btn": ROOT / "aurion_web" / "js" / "expedition.js",
        "expedition-hall-send": ROOT / "aurion_web" / "js" / "expedition.js",
        "expedition-hall-start": ROOT / "aurion_web" / "js" / "expedition.js",
        "expedition-arrival-start": ROOT / "aurion_web" / "js" / "expedition.js",
        "research-tree-start-": ROOT / "aurion_web" / "js" / "research.js",
        "inspector-build-cta": ROOT / "aurion_web" / "js" / "village.js",
        "army-train-": ROOT / "aurion_web" / "js" / "army.js",
        "attack-modal-confirm": ROOT / "aurion_web" / "js" / "combat.js",
    }
    stripped = []
    for testid, jspath in surfaces.items():
        src = jspath.read_text(encoding="utf-8")
        if testid not in src:
            stripped.append(f"{testid} missing from {jspath.name}")
            continue
        # Any wrap variant is acceptable: wrapPendingAck(this,...) or
        # wrapPendingAck(b,...) etc.
        if "wrapPendingAck" not in src:
            stripped.append(f"{jspath.name} has {testid} but no wrapPendingAck call")
    assert not stripped, (
        "R14-D FAIL: R13-C optimistic-ack rollout has regressed on:\n  "
        + "\n  ".join(stripped)
    )


@pytest.mark.xdist_group(name="heavy_io")
def test_r13_c_pending_ack_latency_under_200ms_v1(ui_harness_base_url) -> None:
    """Behavioural cap: a wrapPendingAck-wrapped button sets data-pending
    within 200ms of click. This is the STRICT version of the R12-C1
    latency test, run under load, so we catch a silent regression that
    R12-C1's single-scenario test might miss."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r14d_ack_latency_cap", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3000)

        assert ev.eval("typeof window.wrapPendingAck === 'function'"), (
            "R14-D FAIL: wrapPendingAck not exposed on window"
        )

        # Synthesise a button whose target fn takes 250ms, click it,
        # measure the delay to data-pending.
        ev.eval(
            """
            (function(){
              window.__r14d_slow = function(){ return new Promise(r => setTimeout(r, 250)); };
              const s = document.createElement('div');
              s.innerHTML = '<button type="button" data-testid="r14d-ack-probe" onclick="wrapPendingAck(this,()=>__r14d_slow())">go</button>';
              document.body.appendChild(s);
            })();
            """
        )
        t0 = time.perf_counter()
        latency_ms = ev.eval(
            """
            (async function(){
              const btn = document.querySelector('[data-testid="r14d-ack-probe"]');
              const t0 = performance.now();
              btn.click();
              for (let i=0; i<50; i++){
                if(btn.hasAttribute('data-pending')) return performance.now() - t0;
                await new Promise(r => setTimeout(r, 10));
              }
              return -1;
            })();
            """
        )
        wall_ms = (time.perf_counter() - t0) * 1000
        assert latency_ms is not None and latency_ms >= 0, (
            f"R14-D FAIL: wrapPendingAck probe never set data-pending "
            f"within 500ms. latency={latency_ms} wall={wall_ms:.1f}ms"
        )
        assert latency_ms < 200, (
            f"R14-D FAIL: pending state took {latency_ms:.1f}ms > 200ms cap. "
            f"wall={wall_ms:.1f}ms. R13-C perceived-latency contract broken."
        )
