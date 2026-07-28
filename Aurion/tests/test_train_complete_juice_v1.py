"""North Star P1 (1d) — train-complete juice.

Payoff feedback for a TRAIN order landing: when the garrison grows between refreshes,
`onRefreshJuice()` -> `detectTrainCompletions()` fires a transient "⚔️ +N" badge (mirrors
`flashBuildingComplete` for builds and `animateKeyEarned` for keys). This locks the wiring so
the juice can't silently rot: the detector must be reachable, prime its baseline on first sight
(no spurious badge on load), and pop a correctly-labelled badge on a real garrison increase.

Click-shaped: the harness drives the browser (Playwright); the effect lives in
aurion_web/js/juice.js so there is no API-shape proof for it.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_train_complete_juice_fires_badge_on_garrison_increase_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_train_complete_juice", base_url=ui_harness_base_url, headless=True) as ev:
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

        # Wiring must exist and be reachable.
        wired = ev.eval(
            "({det: typeof detectTrainCompletions==='function', "
            " anim: typeof animateTrainComplete==='function', "
            " onref: typeof onRefreshJuice==='function'})"
        )
        assert wired.get("det") and wired.get("anim") and wired.get("onref"), (
            f"train-complete juice not wired: {wired!r}"
        )

        # First detector pass primes the baseline (S._prevTroops) — must NOT spawn a badge on load.
        ev.eval("detectTrainCompletions();")
        ev.eval("new Promise(r=>setTimeout(r,80))")
        primed = ev.eval("!!document.querySelector('[data-testid=\"troop-fly-badge\"]')")
        assert not primed, "R-P1 FAIL: badge fired on the priming pass (no real increase yet)"

        # Simulate a garrison increase of +4 (a TRAIN batch landed), then run the detector.
        ev.eval(
            "(function(){ var t = (typeof _totalTroops==='function') ? _totalTroops() : 0;"
            " if (typeof S!=='undefined') S._prevTroops = t - 4; })()"
        )
        ev.eval("detectTrainCompletions();")
        ev.eval("new Promise(r=>setTimeout(r,80))")
        badge = ev.eval(
            "(function(){var b=document.querySelector('[data-testid=\"troop-fly-badge\"]');"
            " return b ? b.textContent : null;})()"
        )
        assert badge is not None, "R-P1 FAIL: no troop-fly-badge after a garrison increase"
        assert "4" in str(badge), f"R-P1 FAIL: badge should report the +N delta (+4); got {badge!r}"
        ev.screenshot("train_complete_badge")
