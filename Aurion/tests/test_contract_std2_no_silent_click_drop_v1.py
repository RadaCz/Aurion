"""CONTRACT universal standard 1+2 — a swallowed click must never be silent.

Contract sentences: "Vše klikatelné něco viditelně udělá. Mrtvá CTA
neexistuje." / "Každá akce se potvrdí okamžitě (pending stav)".

Playtester CONTRACT AUDIT 2026-07-16, finding 4: clicks are silently dropped
across the whole UI — 4× "Train +5" produced exactly 1 POST with no
feedback; players re-click into the void. Root cause: ~12 action handlers
guard on the global mutex with `if(S.busy) return;` — a bare return, no
toast, no pending state, nothing.

The fix contract: while an action is in flight, a gated click gives
IMMEDIATE visible feedback (busy toast, throttled). This test slows the
train POST to 1.5 s, fires three real DOM clicks in quick succession, and
requires that the swallowed clicks are either processed later OR visibly
acknowledged — silence is the only failure mode.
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
def test_std2_rapid_train_clicks_are_not_silently_dropped_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence
    import uuid

    with UIEvidence(slice="p1_std2_train_drop", base_url=ui_harness_base_url, headless=True) as ev:
        boot = ev.api_post_json("/api/game/beta/start", {})
        pid, tok = boot["player_id"], boot["session_token"]

        # Barracks so doTrain passes its precondition gates.
        ev.api_post_json(
            "/api/game/quick/build?building=barracks",
            {"player_id": pid, "session_token": tok,
             "client_request_id": f"std2_bar_{uuid.uuid4().hex}"},
        )
        for _ in range(30):
            ev.api_post_json("/api/game/dev/tick?n=1", {})
            st = ev.api_get_json(f"/api/game/status?player_id={pid}")
            blds = (st.get("village") or {}).get("buildings") or {}
            if int(blds.get("barracks") or 0) >= 1:
                break

        _boot_play(ev, ui_harness_base_url, pid, tok)

        # Slow the train POST to 1.5 s + capture toasts and POSTs.
        ev.eval(
            """
            (function(){
              window.__postLog=[]; window.__toasts=[];
              const ot=window.toast;
              window.toast=function(msg,err){
                window.__toasts.push(String(msg||''));
                return typeof ot==='function'?ot.apply(this,arguments):null;
              };
              const of=window.fetch;
              window.fetch=function(u,o){
                const url=String(u);
                if(o && String(o.method||'').toUpperCase()==='POST'){
                  window.__postLog.push(url);
                  if(/quick\\/train/.test(url)){
                    return new Promise(res=>setTimeout(res,1500))
                      .then(()=>of.apply(this,arguments));
                  }
                }
                return of.apply(this,arguments);
              };
            })();
            """
        )

        # Three rapid real invocations of the SAME action the army button
        # fires (doTrain is the onclick handler target). `void` is load-
        # bearing: ev.eval awaits returned promises, and doTrain is async —
        # without it the calls serialize on the 1.5 s slowed POST and never
        # overlap (the first version of this test passed vacuously).
        ev.eval("void doTrain('militia',5,'Militia');")
        ev.eval("new Promise(r=>setTimeout(r,120))")
        ev.eval("void doTrain('militia',5,'Militia');")
        ev.eval("new Promise(r=>setTimeout(r,120))")
        ev.eval("void doTrain('militia',5,'Militia');")

        # Give the slowed pipeline time to settle.
        ev.eval("new Promise(r=>setTimeout(r,2500))")
        posts = [p for p in (ev.eval("window.__postLog||[]") or []) if "quick/train" in str(p)]
        toasts = ev.eval("window.__toasts||[]") or []

        dropped = max(0, 3 - len(posts))
        if dropped:
            # Swallowed clicks MUST produce feedback BEYOND the success
            # toasts of the processed clicks (doTrain toasts once per OK
            # POST — those don't count as drop feedback). At least one
            # extra toast must exist for the swallowed clicks.
            assert len(toasts) >= len(posts) + 1, (
                f"CONTRACT std.2 FAIL (silent click drop): 3 rapid Train clicks "
                f"→ {len(posts)} POST(s), {dropped} swallowed with NO extra "
                f"feedback (toasts={len(toasts)} = success toasts only). "
                f"Players re-click into the void (audit finding 4). "
                f"toasts={toasts!r}"
            )
