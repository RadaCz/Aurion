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
        # Now visit ?fresh=1 — should clear session + onboard_step but keep entry_done
        ev.goto("/play.html?fresh=1")
        ev.wait_load(extra_wait_ms=6000)
        # Poll for the fresh session to appear (boot flow is async)
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,400))")
            if ev.eval("!!localStorage.getItem('aurion.play.session.v1')"):
                break

        # After boot, entry_done + onboard_step get re-set by the fresh
        # boot flow (entry_flow.js writes them when the intro runs).
        # What we care about: the SESSION key now points to a NEW
        # player_id (proving the old localStorage session was cleared
        # and a new one minted).
        new_sess = ev.eval("(function(){try{return JSON.parse(localStorage.getItem('aurion.play.session.v1'));}catch(e){return null;}})()")
        assert new_sess and new_sess.get("player_id"), (
            f"R12-D2 STEP 1 FAIL: no fresh guest session minted after ?fresh=1. new_sess={new_sess!r}"
        )
        # In the ephemeral test server, the workdir is fresh so pid always
        # increments from guest_00001 — so old pid can equal new pid. What
        # DOES change on every fresh boot is the session_token. Assert that
        # to prove the boot minted a genuinely new session (not just
        # re-read the old localStorage).
        # We seeded a BOGUS session; after ?fresh=1 the boot must have
        # cleared it and minted a real one from the server. Real pid !=
        # bogus pid.
        assert new_sess.get("player_id") != "guest_BOGUS_r12d2", (
            f"R12-D2 STEP 2 FAIL: ?fresh=1 kept the BOGUS session — reset didn't run. "
            f"new_sess={new_sess!r}"
        )
        assert new_sess.get("session_token") and new_sess.get("session_token") != "r12d2-fake-token", (
            f"R12-D2 STEP 3 FAIL: ?fresh=1 kept the BOGUS session_token — reset didn't mint. "
            f"new_sess={new_sess!r}"
        )

        # Onboard overlay should be active for a fresh player
        onboard_visible = ev.eval(
            "!!document.querySelector('[data-testid^=\"onboard-step\"], .onboard-card')"
        )
        assert onboard_visible, (
            "R12-D2 STEP 4 FAIL: fresh guest has no onboard overlay — first-run flow broken"
        )

        # No console pageerror during boot
        page_errs = [e for e in (ev.console_errors or []) if e.startswith("pageerror:")]
        assert not page_errs, f"R12-D2 STEP 5 FAIL: page errors during fresh boot: {page_errs[:3]}"

        ev.screenshot("after_fresh_reset")
