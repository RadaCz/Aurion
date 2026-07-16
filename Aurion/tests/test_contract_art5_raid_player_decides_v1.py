"""CONTRACT art. 5 — the raid must be LAUNCHABLE by the player's decision.

Contract sentences: "SCOUT→RAID smyčka (core combat): … Raid CTA přímo z
reportu i mapy → bitva". Universal standard 1: "Vše klikatelné něco viditelně
udělá", standard 2: "Každá akce se potvrdí okamžitě (pending stav)".

Playtester CONTRACT AUDIT 2026-07-16, finding 3:
  a) When outmatched (3 vs 17) the attack modal offers NO launch button at
     all — the confirm silently becomes "Train army" and just switches tabs.
     The player-decides principle (R9-1 applied it to the map sheet: a
     scouted tile ALWAYS exposes Raid) was never applied to the modal.
  d) The attack modal appears only ~6.5 s after the Raid click with zero
     pending state — openAttackModal awaits fetchArmyMission + catalog
     BEFORE rendering anything, so the player reads the CTA as dead.

This suite pins both:
  * With the server mission suggesting "train" (outmatched), the modal must
    STILL offer a launch control; clicking it must POST /api/game/quick/raid.
    Training stays available as a secondary action — honesty (outmatched
    banner) is kept, agency is restored.
  * The modal SHELL must be visible fast even when the mission fetch is slow
    (injected 3 s latency) — no multi-second dead air after the click.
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


@pytest.mark.xdist_group(name="heavy_io")
def test_art5_outmatched_modal_still_offers_launch_v1(ui_harness_base_url) -> None:
    """Force the 'train' mission recommendation and assert the modal still
    lets the player LAUNCH — and that launching POSTs quick/raid."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art5_outmatched_launch", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)

        # Give the player one militia so the launch path has a squad to send.
        ev.api_post_json(
            "/api/game/quick/train?unit=militia&n=2",
            {"player_id": pid, "session_token": tok,
             "client_request_id": f"art5_train_{pid}"},
        )
        for _ in range(30):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            if int((st.get("troops") or {}).get("militia") or 0) >= 1:
                break

        # Force the outmatched shape deterministically: make the army-mission
        # endpoint recommend "train" regardless of world state. This is the
        # exact payload shape the client consumes (decision.primary_action).
        ev.eval(
            """
            (function(){
              window.__postLog=[];
              const of=window.fetch;
              window.fetch=function(u,o){
                const url=String(u);
                if(o && String(o.method||'').toUpperCase()==='POST'){
                  window.__postLog.push(url);
                }
                if(/\\/api\\/game\\/army\\/mission/.test(url)){
                  return Promise.resolve(new Response(JSON.stringify({
                    ok:true,
                    decision:{primary_action:'train', reason:'outmatched'},
                    defense_estimate:{known_units:{militia:17}}
                  }),{status:200,headers:{'Content-Type':'application/json'}}));
                }
                return of.apply(this,arguments);
              };
            })();
            """
        )

        ev.eval("openAttackModal(3, 2, 1);")
        modal = False
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            if ev.eval("!!document.querySelector('[data-testid=\"attack-modal\"]')"):
                modal = True
                break
        assert modal, "art5 pre: attack modal did not open"

        launch = ev.eval(
            "(function(){"
            "const b=document.querySelector('[data-testid=\"attack-modal-confirm\"]');"
            "if(!b) return null;"
            "return {text:(b.textContent||'').trim(), action:b.dataset.missionAction||''};"
            "})()"
        )
        assert launch, "art5 FAIL: no attack-modal-confirm button at all"
        assert str(launch.get("action") or "") != "train", (
            f"CONTRACT art.5 FAIL (player-decides): outmatched modal turned the "
            f"ONLY confirm into '{launch.get('text')}' (mission-action=train) — "
            f"no way to launch the raid. The map sheet honors player-decides "
            f"(R9-1); the modal must too."
        )

        # Click launch → must POST quick/raid (not just switch tabs).
        ev.eval("document.querySelector('[data-testid=\"attack-modal-confirm\"]').click()")
        posted = False
        for _ in range(15):
            ev.eval("new Promise(r=>setTimeout(r,200))")
            posts = ev.eval("window.__postLog||[]")
            if any("quick/raid" in str(p) for p in posts):
                posted = True
                break
        assert posted, (
            f"CONTRACT art.5 FAIL: launch click did not POST quick/raid. "
            f"posts={ev.eval('window.__postLog||[]')!r}"
        )


@pytest.mark.xdist_group(name="heavy_io")
def test_art5_attack_modal_shell_shows_fast_under_latency_v1(ui_harness_base_url) -> None:
    """Inject 3 s latency into the mission fetch; the modal shell (pending
    surface) must be visible well before the data arrives."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_art5_modal_pending", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]
        _boot_play(ev, ui_harness_base_url, pid, tok)

        ev.eval(
            """
            (function(){
              const of=window.fetch;
              window.fetch=function(u,o){
                const url=String(u);
                if(/\\/api\\/game\\/army\\/mission/.test(url)){
                  return new Promise(res=>setTimeout(res,3000)).then(()=>
                    new Response(JSON.stringify({ok:true,decision:{primary_action:'raid'}}),
                      {status:200,headers:{'Content-Type':'application/json'}}));
                }
                return of.apply(this,arguments);
              };
            })();
            """
        )
        # Fire-and-forget: ev.eval awaits returned promises, and
        # openAttackModal is async — `void` keeps this eval from blocking on
        # the 3 s mission fetch (otherwise this test would pass vacuously).
        ev.eval("void openAttackModal(3, 2, 1);")
        # Within 1 s the player must SEE something (shell/skeleton), even
        # though the mission data needs 3 s.
        ev.eval("new Promise(r=>setTimeout(r,900))")
        early = ev.eval(
            "!!document.querySelector('[data-testid=\"attack-modal\"], "
            "[data-testid=\"attack-modal-loading\"]')"
        )
        assert early, (
            "CONTRACT art.5/std.2 FAIL: 900 ms after the raid click there is "
            "NO visible modal or pending surface — with a slow mission fetch "
            "the player stares at dead air (audit: modal after ~6.5 s)."
        )
        # And the full modal must still arrive once data lands.
        full = False
        for _ in range(20):
            ev.eval("new Promise(r=>setTimeout(r,300))")
            if ev.eval("!!document.querySelector('[data-testid=\"attack-modal-confirm\"]')"):
                full = True
                break
        assert full, "art5 FAIL: modal never completed after mission data arrived"
