"""Round-14 BLOK A → B6 progressive rewrite (owner 2026-07-26).

ORIGINAL (R13-D finding F3): the onboarding overlay showed "Step 1 of 6" but clicking "Got it"
didn't advance — the tour died after step 1 (`onboardShouldRun()` early-exited once the stored step
became a number). That guard still holds: the tour must be ALIVE on a fresh guest.

B6 (owner decision): the tour is no longer a linear "STEP X OF 6" march driven by clicking Next
through every step. It is CONTEXTUAL HINTS that subordinate to the taskmaster rail (one leading
voice): a feature is spotlighted only when it is actually available, a step whose target is
hidden/locked (e.g. Kingdom behind a collapsed "More") is SKIPPED, and the tour NEVER falls back to
spotlighting the whole `#primaryScene` — that fallback painted over and pointer-intercepted the
guided CTA at the village→map handoff, deadening the rail's through-line.

This drives the REAL page and asserts the PROGRESSIVE contract (meaningfully, not gutted):
  1. fresh guest → the step-1 hint renders and honestly advertises the tour size (tour is alive),
  2. the tour never adds `.onboard-play-highlight` to the whole scene (`#primaryScene` / body),
  3. a step whose target is HIDDEN (Kingdom behind collapsed "More") is SKIPPED — no card, and no
     whole-scene fallback highlight,
  4. PROGRESSIVE DISCLOSURE: revealing that target (open "More") makes the step's hint appear —
     spotlighting the real control, still never the whole scene.
"""

from __future__ import annotations

import pytest


def _no_whole_scene_highlight(ev) -> bool:
    return ev.eval(
        "(function(){return !document.querySelector('#primaryScene.onboard-play-highlight') "
        "&& !document.querySelector('body.onboard-play-highlight') "
        "&& !(document.body.classList.contains('onboard-play-highlight'));})()"
    )


@pytest.mark.xdist_group(name="heavy_io")
def test_onboarding_tour_is_progressive_and_never_whole_scene_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r14_onboarding_progressive", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1');"
            f"localStorage.setItem('aurion.locale','en');"
            f"localStorage.removeItem('aurion_onboard_step');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)

        # (1) tour is ALIVE on a fresh guest — the step-1 hint renders (the R13-D guard).
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('[data-testid=\"onboard-step-1\"]')"):
                break
        assert ev.eval("!!document.querySelector('[data-testid=\"onboard-step-1\"]')"), (
            "R14/B6 FAIL: the onboarding tour did not render step 1 on a fresh guest (tour died / never started)"
        )
        label1 = ev.eval(
            "(function(){const c=document.querySelector('[data-testid=\"onboard-step-1\"]');"
            "const t=c&&c.querySelector('.onboard-step-tag');return t?(t.textContent||'').trim():null;})()"
        )
        assert label1 and "6" in label1, (
            f"R14 FAIL: step-1 hint must honestly advertise the tour size ('of 6'); got {label1!r}"
        )

        # (2) core B6 invariant — the tour must NEVER spotlight the whole scene.
        assert _no_whole_scene_highlight(ev), (
            "B6 FAIL: the tour added onboard-play-highlight to the whole scene on step 1"
        )
        ev.screenshot("progressive_step1")

        # (3) a HIDDEN-target step (Kingdom behind collapsed 'More') is SKIPPED — no card, no fallback.
        ev.eval("localStorage.setItem('aurion_onboard_step','6'); if(typeof renderOnboardPlay==='function') renderOnboardPlay();")
        ev.eval("new Promise(r=>setTimeout(r,500))")
        assert ev.eval("!document.querySelector('[data-testid=\"onboard-step-6\"]')"), (
            "B6 FAIL: step 6 (Kingdom hidden behind collapsed 'More') must be SKIPPED — no card should render"
        )
        assert _no_whole_scene_highlight(ev), (
            "B6 FAIL: skipping a hidden step must NOT fall back to spotlighting the whole #primaryScene "
            "(that intercepts the guided CTA in the map scene)"
        )

        # (4) progressive disclosure — reveal the target (open 'More') and the step-6 hint appears,
        # spotlighting the real control, still never the whole scene.
        ev.eval(
            "localStorage.setItem('aurion_onboard_step','6');"
            "if(typeof navMoreApplyVisibility==='function') navMoreApplyVisibility();"
            "var m=document.getElementById('navMoreBtn'); if(m) m.click();"
        )
        ev.eval("new Promise(r=>setTimeout(r,300))")
        ev.eval("if(typeof renderOnboardPlay==='function') renderOnboardPlay();")
        shown = False
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval("!!document.querySelector('[data-testid=\"onboard-step-6\"]')"):
                shown = True
                break
        assert shown, (
            "B6 progressive FAIL: once Kingdom is revealed (More open), the step-6 hint must appear "
            "(progressive disclosure — the step resumes when its target becomes available)"
        )
        assert _no_whole_scene_highlight(ev), (
            "B6 FAIL: even when shown, step 6 must spotlight nav-kingdom-btn, never the whole scene"
        )
        ev.screenshot("progressive_step6_after_reveal")
