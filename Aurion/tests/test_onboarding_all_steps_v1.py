"""Round-14 BLOK A (owner: "STEP 1 OF 6" končí na 1 — pravda v
onboardingu, žádný text v UI nesmí slibovat, co není).

R13-D real-arc playtester finding F3: the onboarding overlay shows
"Step 1 of 6" but clicking "Got it" doesn't advance to step 2 — the
tour ends after step 1. Root cause: `onboardShouldRun()` in
`aurion_web/js/onboard_play.js` returned false as soon as the stored
step became a number (not null and not "done"), so `renderOnboardPlay`
early-exited and hid the overlay. The whole 6-step tour was
inaccessible past step 1.

This test drives the full click chain from step 1 through step N,
asserting the overlay's step tag advances on each Next click. It
proves both that steps 2-6 exist (i18n copy present + card renders)
and that the wiring advances cleanly — no false promise in "1 of 6".
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")  # cross-worker serialize per R13-END-post hardening
def test_onboarding_all_six_steps_advance_via_click_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r14_onboarding_all_steps", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        # Fresh guest — onboarding_step localStorage NOT set, so the
        # overlay auto-runs. entry_done skips the intro modal so we land
        # on play.html with the overlay live.
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1');"
            # Clear any prior onboarding progress on this browser origin
            f"localStorage.removeItem('aurion_onboard_step');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)

        # STEP 0: overlay is up on step 1
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('[data-testid=\"onboard-step-1\"]')"):
                break
        assert ev.eval("!!document.querySelector('[data-testid=\"onboard-step-1\"]')"), (
            "R14-A STEP 0 FAIL: onboard-step-1 card didn't render on fresh guest boot"
        )
        step1_label = ev.eval(
            "(function(){const c=document.querySelector('[data-testid=\"onboard-step-1\"]');"
            "if(!c) return null; const t=c.querySelector('.onboard-step-tag');"
            "return t ? (t.textContent||'').trim() : null;})()"
        )
        # Contract: label promises "Step 1 of 6" (or CS equivalent) — the
        # bug this fix closes was that this promise wasn't kept.
        assert step1_label and ("of 6" in step1_label or "z 6" in step1_label or "6" in step1_label), (
            f"R14-A STEP 0 FAIL: step-1 label doesn't advertise a 6-step tour. label={step1_label!r}"
        )
        ev.screenshot("step_1_of_6")

        # Walk all 6 steps. Each click of Next must land the next card
        # within ~2s. Before the fix, click 1→2 would hide the overlay
        # entirely (onboardShouldRun early-exited when stored != null).
        for next_step in range(2, 7):
            btn = ev.eval("!!document.querySelector('[data-testid=\"onboard-next\"]')")
            assert btn, f"R14-A STEP {next_step} FAIL: onboard-next button missing before click"
            ev.eval("document.querySelector('[data-testid=\"onboard-next\"]').click()")
            landed = False
            for _ in range(20):
                ev.eval("new Promise(r=>setTimeout(r,150))")
                if ev.eval(f"!!document.querySelector('[data-testid=\"onboard-step-{next_step}\"]')"):
                    landed = True
                    break
            assert landed, (
                f"R14-A STEP {next_step} FAIL: overlay did not advance to onboard-step-{next_step} within 3s of "
                f"clicking Next. This is the exact bug the playtester found — tour ends after step 1."
            )
            # And the tag must honestly claim "N of 6"
            label = ev.eval(
                f"(function(){{const c=document.querySelector('[data-testid=\"onboard-step-{next_step}\"]');"
                f"if(!c) return null; const t=c.querySelector('.onboard-step-tag');"
                f"return t ? (t.textContent||'').trim() : null;}})()"
            )
            assert label and str(next_step) in label and ("6" in label), (
                f"R14-A STEP {next_step} FAIL: label doesn't say '{next_step} of 6'. label={label!r}"
            )
            ev.screenshot(f"step_{next_step}_of_6")

        # STEP 7 (final): clicking Next on step 6 must set 'done' and
        # close the overlay. No promise of a 7th step.
        assert ev.eval("!!document.querySelector('[data-testid=\"onboard-next\"]')"), (
            "R14-A final: Next button missing on step 6"
        )
        ev.eval("document.querySelector('[data-testid=\"onboard-next\"]').click()")
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,150))")
            if ev.eval("localStorage.getItem('aurion_onboard_step')") == "done":
                break
        assert ev.eval("localStorage.getItem('aurion_onboard_step')") == "done", (
            "R14-A final FAIL: clicking Next on step 6 didn't mark tour done"
        )
        # Overlay hidden after done
        ev.eval("new Promise(r=>setTimeout(r,300))")
        overlay_visible = ev.eval(
            "(function(){const ov=document.getElementById('onboardOverlay');"
            "return !!(ov && ov.style.display !== 'none' && ov.classList.contains('onboard-on'));})()"
        )
        assert not overlay_visible, "R14-A final FAIL: overlay still visible after tour done"
