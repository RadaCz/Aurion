"""Round-12 R12-D2 (owner: "jedno tlačítko reset světa pro nového
testera"). `?fresh=1` URL param clears local session before boot so
a tester link produces a clean-start world every time, no console
errors, onboard overlay shows.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="ui_harness")
def test_fresh_url_param_clean_start_no_errors_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r12_fresh_reset", base_url=ui_harness_base_url, headless=True) as ev:
        # First: land on play.html WITHOUT ?fresh, simulate a previous
        # tester's leftover localStorage (a stale session + onboard done
        # markers).
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        # Seed a BOGUS session so we can prove the ?fresh=1 boot cleared
        # it and re-minted from the server. Ephemeral test server always
        # returns guest_00001 with a deterministic token, so we can't
        # tell "reset happened" from "no reset happened" if we seed a
        # real session; a fake token differs from the real one for sure.
        # Also pre-seed entry_done so headless boot doesn't hang on the
        # interactive intro modal.
        ev.eval(
            "localStorage.setItem('aurion.play.session.v1', JSON.stringify({player_id: 'guest_BOGUS_r12d2', session_token: 'r12d2-fake-token'}));"
            "localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
        )
        # Now visit ?fresh=1. R15 BLOK C (shell.js ~309): ?fresh=1 clears the
        # session AND aurion.entry_done, then shows the full first-time entry
        # flow (identity → faction → doctrine → founding) — it does NOT
        # auto-mint a session anymore (owner: "?fresh=1 = wipe everything, show
        # me the first-time experience"). Verified live 2026-07-17.
        ev.goto("/play.html?fresh=1")
        ev.wait_load(extra_wait_ms=6000)
        # Poll for the entry-flow overlay to appear (boot is async).
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,400))")
            if ev.eval("!!document.querySelector('[data-testid=\"entry-overlay\"], [data-testid=\"entry-step-identity\"]')"):
                break

        # The BOGUS session must be gone (either cleared, or not the bogus one).
        cur_sess = ev.eval("(function(){try{return JSON.parse(localStorage.getItem('aurion.play.session.v1'));}catch(e){return null;}})()")
        assert not (cur_sess and cur_sess.get("player_id") == "guest_BOGUS_r12d2"), (
            f"R15-BLOK-C STEP 1 FAIL: ?fresh=1 kept the BOGUS session — reset didn't run. sess={cur_sess!r}"
        )

        # The first-time entry flow must be showing (locale-independent testids).
        entry_visible = ev.eval(
            "!!document.querySelector('[data-testid=\"entry-overlay\"], [data-testid=\"entry-step-identity\"], .onboard-card')"
        )
        assert entry_visible, (
            "R15-BLOK-C STEP 2 FAIL: fresh guest has no entry-flow overlay — first-run experience broken"
        )

        # No console pageerror during boot
        page_errs = [e for e in (ev.console_errors or []) if e.startswith("pageerror:")]
        assert not page_errs, f"R12-D2 STEP 5 FAIL: page errors during fresh boot: {page_errs[:3]}"

        ev.screenshot("after_fresh_reset")
