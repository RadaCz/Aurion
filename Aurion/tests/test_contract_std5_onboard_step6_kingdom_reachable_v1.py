"""CONTRACT std. 5 — the tour's step-6 promise ("Open Kingdom") must be doable.

Contract sentence: "Hráč vždy ví, co dělat dál (taskmaster/next-action je
vždy platný a proveditelný)."

Playtester CONTRACT AUDIT 2026-07-16, finding 5: onboarding step 6 says
"Open Kingdom — alliance, season, dungeons, and more live in one hub" and
highlights `#navKingdomBtn` — but Act 1 (content_arc suppress_ui:
alliance/season_meta) keeps that button display:none, so the tour points
at a control the player cannot click.

The fix contract: while the tour is at step 6 (and only then), the kingdom
button stays visible so the promised click works; Act pacing resumes after
the tour. This test drives the REAL page: seed a fresh guest at tour step
6, let navMoreApplyVisibility run, then assert the button is visible and
that clicking it opens the kingdom hub modal.
"""

from __future__ import annotations

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_std5_step6_kingdom_button_visible_and_opens_hub_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_std5_step6_kingdom", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        ev.set_viewport("desktop_hd")
        ev.goto("/play.html")
        # Fresh guest at tour step 6 (entry done, tour NOT dismissed).
        ev.eval(
            f"localStorage.setItem('aurion.play.session.v1', "
            f"JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
            f"localStorage.setItem('aurion.entry_done','1');"
            f"localStorage.setItem('aurion_onboard_step','6');"
            f"localStorage.setItem('aurion.locale','en');"
        )
        ev.goto("/play.html")
        ev.wait_load(extra_wait_ms=3500)

        # Sanity: the tour engine is running and stored step is 6.
        running = ev.eval(
            "typeof onboardShouldRun==='function' && onboardShouldRun() "
            "&& Number(typeof onboardStoredStep==='function' ? onboardStoredStep() : -1)===6"
        )
        if not running:
            pytest.skip("std5 pre: tour not active at step 6 on this world state")

        # Act-1 fresh guest: without the fix the arc suppression hides the
        # button; with the fix step 6 keeps it visible.
        ev.eval("if(typeof navMoreApplyVisibility==='function') navMoreApplyVisibility();")
        visible = ev.eval(
            "(function(){const b=document.getElementById('navKingdomBtn');"
            "return b ? getComputedStyle(b).display!=='none' : false;})()"
        )
        assert visible, (
            "CONTRACT std.5 FAIL: tour step 6 says 'Open Kingdom' but "
            "#navKingdomBtn is display:none (Act-1 suppression) — the "
            "next-action is not doable (audit finding 5)."
        )

        # The promised click must actually open the hub.
        ev.eval(
            "(function(){const more=document.getElementById('navMoreBtn');"
            "if(more) more.click();})()"
        )
        ev.eval("new Promise(r=>setTimeout(r,200))")
        ev.eval("document.getElementById('navKingdomBtn').click()")
        opened = False
        for _ in range(12):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval(
                "(function(){const r=document.getElementById('gameModalRoot');"
                "return !!(r && r.classList.contains('open') "
                "&& r.dataset.testid==='kingdom-hub-modal');})()"
            ):
                opened = True
                break
        assert opened, (
            "CONTRACT std.5 FAIL: clicking the step-6 kingdom button did not "
            "open the kingdom hub modal."
        )
