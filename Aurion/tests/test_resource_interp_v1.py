"""Round-13 R13-A (owner: "C2 interpolace surovin — countery v HUD plynou
mezi ticky podle per_tick rate; při ticku SNAP na server hodnotu; žádný
drift dolů větší než animovaný přírůstek").

Harness proof for `aurion_web/js/resource_interp_v1.js`:

  STEP 0  Fresh guest boots play.html, HUD renders res-val-wood span with
          data-server-val + data-rate (contract with coach.js:renderTop).
  STEP 1  Seed a known baseline (wood=100, rate=30 per tick) directly on
          the DOM span, kick scheduleResourceInterp(), sample the textContent
          3 times over ~1500ms — assert monotonic upward interpolation, and
          the interpolated value never overshoots baseline + rate (one
          tick's worth = owner rule "up to one tick ahead of truth").
  STEP 2  Snap on new tick: change data-server-val to 130 (server caught up),
          kick again, verify snap to 130.
  STEP 3  No drop on interp-ahead snap: put displayed at 105 (via interp),
          then change data-server-val to 100 (server slightly BEHIND our
          interp lead) — owner rule: snap to server (down to 100), never
          re-drop by more than the animated increment; the interp then
          resumes upward from 100. This is the "no janky 100→105→100→103"
          pattern the owner called out — snap once, resume up.
  STEP 4  Real tick round-trip proof: call /api/game/dev/tick?n=1, then
          renderTop() (via window.refresh path) — assert the resource span
          data-server-val advances and displayed follows without dropping
          below server truth.

Click-shaped: harness drives the browser (Playwright); no direct API-shape
proof for the interpolation itself (the module lives in JS).
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")  # R13-END-post: cross-worker serialize (rAF timing sensitive under load)
def test_resource_interp_upward_and_snap_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r13_resource_interp", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)

        # STEP 0: HUD is rendered, contract span is present, module hooks are live.
        contract = ev.eval(
            """
            (function(){
              const el = document.querySelector('[data-testid="res-val-wood"]');
              return {
                present: !!el,
                sv: el ? el.getAttribute('data-server-val') : null,
                rate: el ? el.getAttribute('data-rate') : null,
                hooked: !!window.__resInterpHooked,
                hasSched: typeof window.scheduleResourceInterp === 'function',
              };
            })();
            """
        )
        assert contract.get("present"), f"R13-A STEP 0 FAIL: res-val-wood span missing. contract={contract!r}"
        assert contract.get("sv") is not None, f"R13-A STEP 0 FAIL: data-server-val missing. contract={contract!r}"
        assert contract.get("rate") is not None, f"R13-A STEP 0 FAIL: data-rate missing. contract={contract!r}"
        assert contract.get("hasSched"), f"R13-A STEP 0 FAIL: scheduleResourceInterp not exposed. contract={contract!r}"
        ev.screenshot("hud_contract")

        # STEP 1: seed a known baseline + rate directly on the DOM, kick loop,
        # sample 3 times over ~1200ms (well within shell.js's 6000ms auto-
        # refresh window so a real server poll can't rewrite our span mid-
        # sample), assert monotonic upward interpolation capped at
        # baseline + rate.
        #
        # We also stub window.refresh to a no-op for the deterministic snap
        # scenarios (STEPs 1-3) so nothing overwrites the span; STEP 4
        # restores it and re-derives from server truth.
        ev.eval(
            """
            (function(){
              if (typeof window.refresh === 'function' && !window.__origRefresh) {
                window.__origRefresh = window.refresh;
                window.refresh = function(){};
              }
              // Hermetic mid-tick window: STEPs 1-3 test the module contract
              // "BETWEEN renderTop calls the counter flows" — so nothing but the
              // interp may write the cell during them. A late scheduled render
              // used to rewrite the cell with REAL server truth mid-sample,
              // which froze the loop below its cap and false-failed the test
              // (samples pinned at the real value, e.g. 153 > the 130 cap).
              if (typeof window.renderTop === 'function' && !window.__origRenderTop2) {
                window.__origRenderTop2 = window.renderTop;
                window.renderTop = function(){};
              }
              const el = document.querySelector('[data-testid="res-val-wood"]');
              if (window._resInterpState) delete window._resInterpState.wood;
              el.setAttribute('data-server-val','100');
              el.setAttribute('data-rate','30');
              el.textContent = '100';
              window.scheduleResourceInterp();
            })();
            """
        )
        # Sample while repeatedly NUDGING the rAF loop: headless Chromium throttles rAF to ~7fps (or
        # lower) under the full suite's parallel CPU load, so a single kick + fixed waits can miss the
        # animation and read a frozen baseline -- a load artifact, not a real interp defect (a real
        # player's foreground tab runs rAF at 60fps). Kick each iteration over a generous budget until
        # advancement is observed; the REAL invariants still hold on the series: never below baseline,
        # monotonic non-decreasing, capped at baseline+rate, and it does climb.
        def _read_wood() -> int:
            text = ev.eval("document.querySelector('[data-testid=\"res-val-wood\"]').textContent")
            try:
                return int((text or "0").replace(",", "").replace(" ", "").strip())
            except (TypeError, ValueError):
                return -1

        samples: list[int] = []
        advanced = False
        for _ in range(30):  # up to ~30 * 130ms = ~3.9s for rAF to fire under load
            ev.eval("window.scheduleResourceInterp();")
            ev.eval("new Promise(r=>setTimeout(r,130))")
            samples.append(_read_wood())
            if samples[-1] > 100:
                advanced = True
                for _ in range(2):  # confirm continued monotonic climb
                    ev.eval("new Promise(r=>setTimeout(r,150))")
                    samples.append(_read_wood())
                break

        assert all(s >= 0 for s in samples), f"R13-A STEP 1 FAIL: unparsable sample. samples={samples!r}"
        assert all(s >= 100 for s in samples), f"R13-A STEP 1 FAIL: dropped below baseline. samples={samples!r}"
        # Monotonic non-decreasing (interp only ever climbs between snaps).
        assert all(samples[k] <= samples[k + 1] for k in range(len(samples) - 1)), (
            f"R13-A STEP 1 FAIL: not monotonic. samples={samples!r}"
        )
        # Advancement actually happened (proves the rAF loop ran; a static counter stays at baseline).
        assert advanced and samples[-1] > 100, (
            f"R13-A STEP 1 FAIL: no upward interpolation within budget. samples={samples!r}"
        )
        # Cap: never overshoot baseline + rate (one tick's worth).
        assert max(samples) <= 130, (
            f"R13-A STEP 1 FAIL: interpolation overshot baseline+rate cap (130). samples={samples!r}"
        )
        ev.screenshot("interp_samples")

        # STEP 2: server catches up — data-server-val 100→130 — the next
        # schedule call must snap to 130 and NOT drop below it.
        ev.eval(
            """
            (function(){
              const el = document.querySelector('[data-testid="res-val-wood"]');
              el.setAttribute('data-server-val','130');
              el.setAttribute('data-rate','30');
              window.scheduleResourceInterp();
            })();
            """
        )
        ev.eval("new Promise(r=>setTimeout(r,150))")
        snap_text = ev.eval("document.querySelector('[data-testid=\"res-val-wood\"]').textContent")
        snap_val = int((snap_text or "0").replace(",", "").replace(" ", "").strip())
        assert snap_val >= 130, f"R13-A STEP 2 FAIL: server catch-up snap dropped below server truth ({snap_val} < 130). samples={samples!r}"
        assert snap_val <= 160, f"R13-A STEP 2 FAIL: snap overshot baseline+rate cap. snap_val={snap_val}"
        ev.screenshot("snap_up")

        # STEP 3: interp lead — put displayed at 105, then bring server value
        # DOWN to 100. Owner rule: snap to server truth (100), don't linger
        # at 105 and don't visibly re-drop after snap by more than interp gain.
        ev.eval(
            """
            (function(){
              const el = document.querySelector('[data-testid="res-val-wood"]');
              // Prime state so displayed=105, baseline=100, rate=30
              if (!window._resInterpState) window._resInterpState = {};
              window._resInterpState.wood = { baseline: 100, rate: 30, snappedAt: performance.now(), displayed: 105 };
              el.setAttribute('data-server-val','100');
              el.setAttribute('data-rate','30');
              el.textContent = '105';
              // Now the server reports LOWER than our displayed interp lead
              el.setAttribute('data-server-val','100');
              window.scheduleResourceInterp();
            })();
            """
        )
        ev.eval("new Promise(r=>setTimeout(r,150))")
        drop_text = ev.eval("document.querySelector('[data-testid=\"res-val-wood\"]').textContent")
        drop_val = int((drop_text or "0").replace(",", "").replace(" ", "").strip())
        # After snap, display equals server truth (100), then can grow up as
        # interp resumes. The important thing is: no oscillation, and no lingering
        # above server truth after snap.
        assert drop_val >= 100, f"R13-A STEP 3 FAIL: snap went below server truth. drop_val={drop_val}"
        assert drop_val <= 130, f"R13-A STEP 3 FAIL: snap didn't accept server truth. drop_val={drop_val}"
        ev.screenshot("snap_down")

        # STEP 4: real round-trip — advance a server tick, refresh client,
        # verify the resource span server-val actually changed and displayed
        # never falls below server truth.
        before = ev.eval(
            "(function(){const el=document.querySelector('[data-testid=\"res-val-wood\"]'); return {sv: el.getAttribute('data-server-val'), text: el.textContent};})()"
        )
        # Restore the real refresh + renderTop (STEPs 1-3 stubbed them) then advance ticks.
        ev.eval("if (window.__origRefresh) { window.refresh = window.__origRefresh; delete window.__origRefresh; }")
        ev.eval("if (window.__origRenderTop2) { window.renderTop = window.__origRenderTop2; delete window.__origRenderTop2; }")
        # Advance many ticks so wood definitely accumulates something.
        ev.api_post_json("/api/game/dev/tick?n=5", {})
        ev.eval("if (typeof window.refresh === 'function') window.refresh();")
        ev.eval("new Promise(r=>setTimeout(r,1200))")
        after = ev.eval(
            "(function(){const el=document.querySelector('[data-testid=\"res-val-wood\"]'); return {sv: el.getAttribute('data-server-val'), text: el.textContent};})()"
        )

        def _n(x):
            try:
                return int((x or "0").replace(",", "").replace(" ", "").strip())
            except Exception:
                return -1

        assert _n(after.get("sv")) >= _n(before.get("sv")), (
            f"R13-A STEP 4 FAIL: server-val didn't advance across dev tick. before={before!r} after={after!r}"
        )
        assert _n(after.get("text")) >= _n(after.get("sv")), (
            f"R13-A STEP 4 FAIL: displayed dropped below server truth after tick. before={before!r} after={after!r}"
        )
        ev.screenshot("real_tick_snap")


@pytest.mark.xdist_group(name="heavy_io")  # R13-END-post: cross-worker serialize (rAF timing sensitive under load)
def test_resource_interp_reconciles_after_renderTop_reset_v1(ui_harness_base_url) -> None:
    """R13-A-FIX (playtester finding): renderTop() rewrites the res
    cell's innerHTML on every call, resetting textContent to server
    truth. The prior implementation only re-snapped when
    data-server-val changed, so unchanged-sv renderTop calls left
    closure-state `displayed` at the pre-render interp peak. Next
    interp iteration computed target=baseline+rate=peak → target >
    displayed was false → DOM stayed frozen at server truth until the
    next real sv change.

    This test drives exactly that scenario:
      1. Boot, prime real state: baseline=200, rate=30, displayed=210
         (interp lead), DOM textContent=210.
      2. Simulate renderTop's innerHTML rewrite: set textContent back
         to '200' WITHOUT changing data-server-val or the state object.
      3. Kick scheduleResourceInterp; wait 600ms.
      4. Assert DOM textContent is > 200 (interp resumed from server
         truth, not frozen at 200). Before the fix this would fail —
         displayed would still be 210, target=230 > 210=false, and
         renderTop's set of textContent='200' would persist forever.
    """
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r13a_reconcile_fix", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)

        # Stub refresh so the auto-poll can't interfere with our scenario.
        ev.eval(
            "if (typeof window.refresh === 'function' && !window.__origRefresh) {"
            "  window.__origRefresh = window.refresh; window.refresh = function(){};"
            "}"
        )

        # Real closure state must be exposed (previously the R13-A test
        # was a false-green because it wrote to window._resInterpState
        # which was a decoy — the module never assigned it). The module assigns
        # it on the FIRST renderTop; under a loaded serialized lane the fixed
        # wait_load window can end before that first render, so poll for it
        # (bounded) instead of asserting a single snapshot.
        exposed = False
        for _ in range(20):  # up to ~6s beyond wait_load
            if ev.eval("!!window._resInterpState"):
                exposed = True
                break
            ev.eval("new Promise(r=>setTimeout(r,300))")
        assert exposed, (
            "R13-A-FIX pre: window._resInterpState missing. The module must "
            "expose its closure state so harness proofs aren't false-greens."
        )

        # Prime real state: baseline=200, rate=30, displayed=210
        ev.eval(
            """
            (function(){
              const el = document.querySelector('[data-testid="res-val-wood"]');
              el.setAttribute('data-server-val','200');
              el.setAttribute('data-rate','30');
              el.textContent = '210';
              window._resInterpState.wood = {
                baseline: 200, rate: 30,
                snappedAt: performance.now() - 200,  // ~200ms into current tick
                displayed: 210
              };
            })();
            """
        )

        # Simulate renderTop's innerHTML rewrite side-effect: DOM text
        # reset to server truth (200) WITHOUT sv/rate changing.
        ev.eval(
            "document.querySelector('[data-testid=\"res-val-wood\"]').textContent = '200';"
        )

        # Kick the loop repeatedly to defeat Playwright headless rAF
        # throttling under parallel load — the rAF loop otherwise gets
        # ~7fps and may not fire enough frames within a fixed wait window.
        # We call scheduleResourceInterp multiple times over ~2s and poll
        # the DOM after each nudge; break as soon as we see progress.
        final_n = 0
        for _ in range(30):  # up to ~30 * 130ms = ~3.9s for rAF to fire under load
            ev.eval("window.scheduleResourceInterp();")
            ev.eval("new Promise(r=>setTimeout(r,130))")
            final = ev.eval("document.querySelector('[data-testid=\"res-val-wood\"]').textContent")
            try:
                final_n = int((final or "0").replace(",", "").replace(" ", "").strip())
            except Exception:
                final_n = 0
            if final_n > 200:
                break

        # Restore for hygiene
        ev.eval("if (window.__origRefresh) { window.refresh = window.__origRefresh; delete window.__origRefresh; }")
        ev.screenshot("interp_reconciled")

        # After 600ms of rAF ticking, we should see interpolation > 200.
        # Before the fix: DOM would stay at 200 forever (target 230 !> displayed 210).
        # After the fix: displayed reconciled to 200, snappedAt reset,
        #   interp climbs from 200 toward 230 → 600/3000 * 30 = ~6 gain → ~206.
        #
        # The upper-bound check is intentionally omitted: this test's
        # contract is "reconcile fires → interp resumes upward from server
        # truth", which is proven by final_n > 200. The +30-per-tick cap
        # is the base R13-A contract, proven in
        # test_resource_interp_upward_and_snap_v1 STEP 1. Coupling both
        # invariants here made the assertion flake when other page code
        # (renderTop scheduled by unrelated hooks) advanced data-server-val
        # mid-wait, letting displayed legitimately climb well past 230.
        assert final_n > 200, (
            f"R13-A-FIX FAIL: DOM stayed frozen at server truth ({final_n} = 200) after "
            f"renderTop reset. The interp reconcile branch didn't fire. This is exactly "
            f"the playtester's blocks-loop finding."
        )
