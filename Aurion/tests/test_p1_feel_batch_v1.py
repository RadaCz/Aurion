"""Ship-path Phase 1 (FEEL) batch locks — optimistic pending kinds, live ETA, juice one-shots.

One compact session guarding the three P1 mechanisms against silent rot:
  1b — registerPendingOrder renders an instant Active Orders row for EVERY kind the
       core actions register (train/march/dungeon/expedition/research), not just build.
  1a — eta_live_v1 is loaded, stamps `.eta-live[data-eta-tick]` spans, and its 1s loop
       rewrites them (the countdown visibly ticks between polls).
  1d — the one-shot juice surface exists end to end: gear/reward/level badges, defeat +
       threat stings, and the dungeon-cleared overlay (victory chrome + gear CTA).

Click-shaped: the harness drives the real browser; these are UI-only mechanisms.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_p1_feel_batch_mechanisms_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_feel_batch", base_url=ui_harness_base_url, headless=True) as ev:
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

        # --- 1b: every pending kind renders an instant Active Orders row -----------
        ev.eval("if(typeof switchTab==='function') switchTab('map');")
        ev.eval("new Promise(r=>setTimeout(r,400))")
        ev.eval(
            "registerPendingOrder('march','7,3','(7,3)');"
            "registerPendingOrder('dungeon','9,9','(9,9)');"
            "registerPendingOrder('expedition','ruins_01','Old Ruins');"
            "registerPendingOrder('research','tactics_1','Tactics I');"
            "registerPendingOrder('train','militia', t('orders.trainLine',{n:5,unit:'Militia'}));"
        )
        ev.eval("new Promise(r=>setTimeout(r,250))")
        rows = ev.eval(
            "Array.from(document.querySelectorAll('[data-testid=\"active-orders-row\"]'))"
            ".map(r=>r.textContent).join('|')"
        )
        for token in ("(7,3)", "(9,9)", "Old Ruins", "Tactics I", "Militia"):
            assert token in (rows or ""), f"P1-1b FAIL: pending row for {token!r} missing. rows={rows!r}"
        pending_label = ev.eval("t('orders.pending')")
        assert pending_label and pending_label in rows, (
            f"P1-1b FAIL: pending rows must carry the honest queued label. rows={rows!r}"
        )

        # --- 1a: live ETA module + ticking loop -----------------------------------
        wired = ev.eval(
            "({fn: typeof etaLiveSpanHtml==='function', loop: !!window.__etaLiveTimer})"
        )
        assert wired.get("fn") and wired.get("loop"), f"P1-1a FAIL: eta_live_v1 not wired: {wired!r}"
        # Prime a LIVE tick phase (the harness world has no ticker, so the pulse
        # is stale and the countdown honestly freezes — correct for a paused
        # world, wrong for this probe). With lastMs=now the in-tick remainder
        # drains in real time, exactly like the live stack.
        ev.eval(
            "S._tickPulse={lastTick:Number(S.status.tick)||0, lastMs:Date.now(), intervalMs:3000};"
        )
        # Stamp a span for a far-future tick directly (render-path helper), then
        # verify the 1s loop rewrites its text as wall-clock advances.
        ev.eval(
            "(function(){var d=document.createElement('div'); d.id='__p1a_probe';"
            "d.innerHTML=etaLiveSpanHtml((Number(S.status.tick)||0)+200);"
            "document.body.appendChild(d);})()"
        )
        # 4 samples 700ms apart: the pre-pulse fallback phase wraps every ~3s, so
        # two samples can alias to the same text — but a WORKING 1s loop cannot
        # produce four identical samples across 2.1s (at most one wrap in-window).
        samples = []
        for _ in range(4):
            samples.append(ev.eval("document.querySelector('#__p1a_probe .eta-live').textContent"))
            ev.eval("new Promise(r=>setTimeout(r,700))")
        ev.eval("document.querySelector('#__p1a_probe').remove()")
        assert all(samples) and len(set(samples)) >= 2, (
            f"P1-1a FAIL: eta-live span did not tick across samples {samples!r}"
        )

        # --- 1d: one-shot juice surface -------------------------------------------
        ev.eval("animateGearDrop('Iron Helm'); animateRewardClaim({wood:10}); animateDefeatSting(); animateThreatSting();")
        ev.eval("new Promise(r=>setTimeout(r,150))")
        present = ev.eval(
            "({gear: !!document.querySelector('[data-testid=\"gear-fly-badge\"]'),"
            " reward: !!document.querySelector('[data-testid=\"reward-fly-badge\"]'),"
            " defeat: !!document.querySelector('[data-testid=\"defeat-sting\"]'),"
            " threat: !!document.querySelector('[data-testid=\"threat-sting\"]')})"
        )
        for k in ("gear", "reward", "defeat", "threat"):
            assert present.get(k), f"P1-1d FAIL: one-shot {k} did not render. present={present!r}"

        shown = ev.eval("showDungeonClearedMoment(5,5)")
        assert shown, "P1-1d FAIL: showDungeonClearedMoment returned falsy"
        head = ev.eval("(document.querySelector('#victoryMoment .v-head')||{}).textContent||''")
        assert "Dungeon" in head, f"P1-1d FAIL: cleared overlay head wrong: {head!r}"
        assert ev.eval("!!document.querySelector('[data-testid=\"dungeon-clear-view-gear\"]')"), (
            "P1-1d FAIL: cleared overlay lacks the gear CTA"
        )
        ev.eval("dismissVictory()")
        ev.eval("new Promise(r=>setTimeout(r,150))")
        assert ev.eval("!document.body.classList.contains('victory-active')"), (
            "P1-1d FAIL: dismissVictory did not clear the overlay state"
        )
        ev.screenshot("p1_feel_batch")
