"""CONTRACT art. 7 — every dungeon-entry click must lead to the WORKING flow.

Contract sentence: "DUNGEON: klíč → výprava do kobky → gear drop → nasadit →
viditelně silnější v boji." Universal standard 1: "Vše klikatelné něco
viditelně udělá."

Playtester CONTRACT AUDIT 2026-07-16, finding 2 root cause: the client has
TWO dungeon systems. The combat-based DUNGEON_RAID flow (combat.js
openDungeonRaidModal) is complete: squad picker → battle → report → replay →
gear. The march-based DUNGEON_ENTER flow (POST /api/game/quick/dungeon_enter)
locks the squad into a TRAVELING run that then waits for DUNGEON_CHOOSE
steps — and NO client surface exists for those choices (0 references in
aurion_web/js). Any entry point that routes a player into DUNGEON_ENTER is a
silent sink: squad+key consumed, nothing ever comes back.

This suite pins the reroute:
  * doFlowAction({api:"/api/game/quick/dungeon_enter",...}) must open the
    dungeon-raid modal and must NOT POST to quick/dungeon_enter.
  * dungeonSuggestionAction() (next-action chip / shell rail path) must do
    the same.
"""

from __future__ import annotations

import pytest


def _boot_play(ev, base_url: str, pid: str, tok: str) -> None:
    ev.set_viewport("desktop_hd")
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', "
        f"JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1');"
        f"localStorage.setItem('aurion_onboard_step','done');"
        f"localStorage.setItem('aurion.locale','en');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3500)


def _instrument_fetch(ev) -> None:
    ev.eval(
        """
        (function(){
          window.__postLog = [];
          const of = window.fetch;
          window.fetch = function(url, opts){
            try{
              if(opts && String(opts.method||'').toUpperCase()==='POST'){
                window.__postLog.push(String(url));
              }
            }catch(_e){}
            return of.apply(this, arguments);
          };
        })();
        """
    )


@pytest.mark.xdist_group(name="heavy_io")
def test_art7_flow_action_dungeon_enter_opens_raid_modal_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art7_route_flowaction", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)
        _instrument_fetch(ev)

        ev.eval(
            "doFlowAction({api:'/api/game/quick/dungeon_enter',"
            "payload:{x:7,y:3}, label:'Enter dungeon'});"
        )
        modal = False
        for _ in range(10):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval("!!document.querySelector('[data-testid=\"dungeon-raid-modal\"]')"):
                modal = True
                break
        posts = ev.eval("window.__postLog || []")
        enter_posts = [p for p in posts if "dungeon_enter" in str(p)]
        assert modal, (
            "CONTRACT art.7 FAIL: doFlowAction(quick/dungeon_enter) did not open "
            "the dungeon-raid modal — player is routed into the DUNGEON_ENTER "
            f"sink (no choose UI exists). posts={posts!r}"
        )
        assert not enter_posts, (
            f"CONTRACT art.7 FAIL: quick/dungeon_enter was still POSTed "
            f"({enter_posts!r}) — squad+key would be silently locked into a "
            f"run with no continuation UI."
        )


@pytest.mark.xdist_group(name="heavy_io")
def test_art7_dungeon_suggestion_click_opens_raid_modal_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art7_route_suggestion", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)
        _instrument_fetch(ev)

        # Seed the suggestion the way the server shapes it (x, y, tier) with
        # no explicit action → exercises dungeonSuggestionAction's own path.
        ev.eval(
            "S.status = S.status || {};"
            "S.status.dungeon_suggestion = {x: 7, y: 3, tier: 1};"
            "dungeonSuggestionAction();"
        )
        modal = False
        for _ in range(10):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval("!!document.querySelector('[data-testid=\"dungeon-raid-modal\"]')"):
                modal = True
                break
        posts = ev.eval("window.__postLog || []")
        enter_posts = [p for p in posts if "dungeon_enter" in str(p)]
        assert modal, (
            "CONTRACT art.7 FAIL: dungeonSuggestionAction did not open the "
            f"dungeon-raid modal. posts={posts!r}"
        )
        assert not enter_posts, (
            f"CONTRACT art.7 FAIL: dungeonSuggestionAction still POSTs "
            f"quick/dungeon_enter ({enter_posts!r})."
        )
